# Plan: only good units count as received

Decisions: D-024, D-025.

1. Tests first in `supplier_graph/tests.py` (cases 1-5); update baseline test 3, which expected damaged units to count.
2. Change `_apply_receipt` in `views.py`.
3. Update README, `CLAUDE.md` and the decision log.
4. Run the checks, break the code on purpose, try the demo page.
