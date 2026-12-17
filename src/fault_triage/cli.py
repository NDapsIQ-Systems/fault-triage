"""Command line. Exit codes: 0 ok, 1 an evaluation gate failed, 2 usage or input error, 3 escalated to a person."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from pydantic import ValidationError

from .graph import build_graph, evaluate, load_runbooks

MAX_BYTES = 500_000


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fault-triage", description=__doc__)
    ap.add_argument("--runbooks", default="data/runbooks.json", help="runbooks JSON (default data/runbooks.json)")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("triage", help="diagnose one log")
    t.add_argument("file", help="log file, or - for standard input")
    t.add_argument("--format", choices=["md", "json"], default="md")
    e = sub.add_parser("eval", help="score the triage on labelled cases")
    e.add_argument("--cases", default="data/cases.json")
    e.add_argument("--split", default="holdout", help="split the gate applies to (default holdout)")
    e.add_argument("--min-accuracy", type=float, default=0.9)
    e.add_argument("--max-confident-wrong", type=int, default=0)
    args = ap.parse_args(argv)
    level = logging.INFO if args.verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(message)s")
    try:
        runbooks = load_runbooks(Path(args.runbooks))
        if args.cmd == "triage":
            raw = sys.stdin.buffer.read(MAX_BYTES + 1) if args.file == "-" else Path(args.file).read_bytes()
            if len(raw) > MAX_BYTES:
                raise ValueError(f"log is larger than {MAX_BYTES} bytes")
            out = build_graph(runbooks).invoke({"log": raw.decode("utf-8", errors="replace")})
            if args.format == "json":
                keys = ("category", "confidence", "route", "steps", "facts")
                print(json.dumps({k: out[k] for k in keys}, indent=2))
            else:
                print(out["report"])
            return 3 if out["route"] == "escalate" else 0
        cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = evaluate(runbooks, cases)
    print(json.dumps(result, indent=2))
    gate = result.get(args.split)
    if gate is None:
        print(f"error: no cases in split '{args.split}'", file=sys.stderr)
        return 2
    failed = gate["accuracy"] < args.min_accuracy or gate["confident_wrong"] > args.max_confident_wrong
    return 1 if failed else 0
