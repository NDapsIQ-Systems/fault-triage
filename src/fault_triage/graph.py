"""Fault triage: error logs in, a likely cause and runbook steps out, or an escalation to a person.

Two ideas matter here. The agent says how confident it is and hands over when it is not, and the
whole thing is measured against labelled cases (`evaluate`) so a change cannot quietly make it worse.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, Field, field_validator

from .llm import ask_json

CONFIDENCE_FLOOR = 0.6  # below this, a person decides
MAX_LOG_CHARS = 50_000


class Runbook(BaseModel):
    category: str = Field(min_length=1)
    keywords: list[str] = Field(min_length=1)
    steps: list[str] = Field(min_length=1)


class Diagnosis(BaseModel):
    category: str
    reason: str = ""


class State(TypedDict, total=False):
    log: str
    facts: dict[str, Any]
    scores: dict[str, int]
    category: str
    confidence: float
    route: Literal["recommend", "escalate"]
    steps: list[str]
    report: str


class RunbookSet(BaseModel):
    books: list[Runbook]

    @field_validator("books")
    @classmethod
    def _unique_categories(cls, books: list[Runbook]) -> list[Runbook]:
        names = [b.category for b in books]
        dupes = sorted({n for n in names if names.count(n) > 1})
        if dupes:
            raise ValueError(f"duplicate runbook categories: {', '.join(dupes)}")
        return books


def load_runbooks(path: Path) -> list[Runbook]:
    return RunbookSet(books=json.loads(path.read_text(encoding="utf-8"))).books


def redact(text: str) -> str:
    """Remove personal and network details before any text leaves for a model."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
    text = re.sub(r"\b(?:\d[ -]?){13,19}\b", "[card]", text)
    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "[ip]", text)
    return re.sub(r"\+?\d[\d ()-]{8,}\d", "[phone]", text)


def parse(state: State) -> dict[str, Any]:
    """Pull out the facts a person would look for first."""
    log = state["log"][:MAX_LOG_CHARS]
    return {"log": log, "facts": {
        "error_codes": sorted(set(re.findall(r"\b(?!ORD-)[A-Z]{2,5}-\d{3,5}\b", log))),
        "lines": len([ln for ln in log.splitlines() if ln.strip()]),
        "truncated": len(state["log"]) > MAX_LOG_CHARS,
    }}


def make_classify(runbooks: list[Runbook]) -> Any:
    def classify(state: State) -> dict[str, Any]:
        low = state["log"].lower()
        scores = {r.category: sum(1 for k in r.keywords if k.lower() in low) for r in runbooks}
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        top, second = ranked[0][1], ranked[1][1] if len(ranked) > 1 else 0
        confidence = round(top / (top + second + 1), 2)  # one clear winner scores high; ties score low
        category = ranked[0][0] if top > 0 else "unknown"
        # A model may re-rank only when the rules are unsure, and may only pick a known category.
        # Its pick never raises confidence, so a person still reviews anything the rules doubted.
        if confidence < CONFIDENCE_FLOOR:
            pick = ask_json(
                "Pick the most likely fault category for this log. "
                f"Allowed: {[r.category for r in runbooks]}. "
                'Return {"category": "...", "reason": "..."}.',
                redact(state["log"]), Diagnosis, Diagnosis(category=category),
            )
            if pick.category in scores and pick.category != category:
                category = pick.category
        return {"scores": scores, "category": category, "confidence": confidence}
    return classify


def decide(state: State) -> str:
    unsure = state["category"] == "unknown" or state["confidence"] < CONFIDENCE_FLOOR
    return "escalate" if unsure else "recommend"


def make_recommend(runbooks: list[Runbook]) -> Any:
    by_cat = {r.category: r for r in runbooks}

    def recommend(state: State) -> dict[str, Any]:
        steps = by_cat[state["category"]].steps
        lines = [f"# Diagnosis: {state['category']} (confidence {state['confidence']})", "",
                 f"Error codes: {', '.join(state['facts']['error_codes']) or 'none found'}", "",
                 "## Suggested steps", "", *(f"{i}. {s}" for i, s in enumerate(steps, 1))]
        return {"route": "recommend", "steps": steps, "report": "\n".join(lines)}
    return recommend


def escalate(state: State) -> dict[str, Any]:
    ranked = sorted(state["scores"].items(), key=lambda kv: -kv[1])[:2]
    lines = ["# Needs a person", "",
             f"Confidence {state['confidence']} is below {CONFIDENCE_FLOOR}.",
             "Closest matches: " + ", ".join(f"{c} ({n} hits)" for c, n in ranked),
             f"Error codes: {', '.join(state['facts']['error_codes']) or 'none found'}",
             "", "Attach the original log. Do not run any runbook step until a person has chosen one."]
    return {"route": "escalate", "steps": [], "report": "\n".join(lines)}


def build_graph(runbooks: list[Runbook]) -> CompiledStateGraph[Any, Any, Any, Any]:
    g = StateGraph(State)
    g.add_node("parse", parse)
    g.add_node("classify", make_classify(runbooks))
    g.add_node("recommend", make_recommend(runbooks))
    g.add_node("escalate", escalate)
    g.add_edge(START, "parse")
    g.add_edge("parse", "classify")
    g.add_conditional_edges("classify", decide, ["recommend", "escalate"])
    g.add_edge("recommend", END)
    g.add_edge("escalate", END)
    return g.compile()


def evaluate(runbooks: list[Runbook], cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Run labelled cases. `expected` is a category, or "escalate" when a person should decide.

    `confident_wrong` is the number that matters most: answers given with confidence that were
    wrong. Escalating when unsure is cheap; a confident wrong answer is not.
    """
    graph = build_graph(runbooks)
    result: dict[str, Any] = {}
    for split in sorted({c.get("split", "dev") for c in cases}):
        part = [c for c in cases if c.get("split", "dev") == split]
        misses, confident_wrong = [], 0
        for case in part:
            out = graph.invoke({"log": case["log"]})
            got = out["category"] if out["route"] == "recommend" else "escalate"
            if got != case["expected"]:
                misses.append({"id": case["id"], "expected": case["expected"], "got": got})
                confident_wrong += got != "escalate"
        result[split] = {
            "total": len(part), "correct": len(part) - len(misses),
            "accuracy": round((len(part) - len(misses)) / len(part), 2),
            "confident_wrong": confident_wrong, "misses": misses,
        }
    return result
