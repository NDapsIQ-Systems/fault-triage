# Contributing

Small, focused changes are easiest to review.

1. `pip install -e ".[dev]"`
2. Before you push: `ruff check .`, `mypy src`, `pytest`. CI runs the same and fails under 90% test coverage.
3. New behaviour needs a test, including the failure case. A graph change needs a test for the new edge.
4. Keep the offline promise: tests must pass with no network and no API key.

This is one of the NDapsIQ AI examples (Fault triage). Each one stands alone.
