# Fault triage

[![ci](https://github.com/NDapsIQ-Systems/fault-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/NDapsIQ-Systems/fault-triage/actions/workflows/ci.yml) [![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

> An AI helper that is confidently wrong at 3 a.m. is worse than no helper.

## The scenario
An on-call engineer gets a log at 3 a.m. This tool pulls out the error codes, matches the log to a runbook, and suggests the steps. When it is **not sure, it says so** and hands over: it shows the closest matches, attaches no steps, and tells the human not to run anything until they choose.

```
$ fault-triage triage log.txt        # clear case
# Diagnosis: payment_timeout (confidence 0.83)
1. Check the payment provider status page. ...

$ fault-triage triage vague.txt      # exit code 3
# Needs a person
Confidence 0.0 is below 0.6. ...
```

```mermaid
flowchart LR
  A[parse log facts] --> B[score against runbooks] --> C{confident enough?}
  C -- yes --> D[recommend runbook steps]
  C -- no --> E[escalate to a person]
  C -. unsure only .-> M[(model may break a tie, redacted input)] -.-> E
```

## It is graded, and the grade can fail the build
```
fault-triage eval            # prints dev and holdout results
```
The labelled cases are split into a **dev** set (used while building the rules) and a **holdout** set (not used for tuning). CI fails if holdout accuracy drops below 90%, **or if any answer is confidently wrong**. Escalating when unsure is cheap; a confident wrong answer is not, so it has its own limit of zero.

## Run it
```
pip install -e ".[dev]"
fault-triage triage path/to/log.txt            # exit 0 recommended, 3 needs a person
fault-triage triage - --format json < log.txt
fault-triage eval --min-accuracy 0.9 --max-confident-wrong 0
pytest
```
Run from this folder so the default `data/` paths resolve, or pass `--runbooks` and `--cases`.

## Engineering notes
- **Confidence is built in.** One clear winner scores high; ties score low and escalate.
- **The model only breaks ties between known categories** and only when the rules are unsure; it cannot invent a category, and its pick never raises confidence.
- **Privacy by default.** Emails, card numbers, IPs and phone numbers are removed before any text goes to a model. A test checks the model never sees them.
- **Runbooks are validated** (unique categories, at least one keyword and step each).
- **Large logs are cut and flagged,** not silently trusted.

## Limits
The labelled cases were written by the same person as the rules, so the holdout set is a discipline, not independent proof. 100% on invented cases is a floor, not a promise. Measure on your own past faults before relying on it.

## Stands alone, part of a set
This repository is complete on its own: its own tests, container, CI and licence. It is one of five NDapsIQ AI examples, all built on the same principle: *certainty where it counts, AI where it helps*.

- [Requirements review](https://github.com/NDapsIQ-Systems/requirements-review)
- [Guarded actions](https://github.com/NDapsIQ-Systems/guarded-actions)
- [Legacy modernization planner](https://github.com/NDapsIQ-Systems/legacy-modernization-planner)
- [API design reviewer](https://github.com/NDapsIQ-Systems/api-design-reviewer)

Services and contact: [ndapsiq.com](https://www.ndapsiq.com)
