# Slice: test baseline (plan)

Relies on: D-001, D-004 to D-009.

## Steps
1. Pin dependencies in `requirements.txt` (exact versions, including indirect ones); add `requirements-dev.txt` (ruff, hunter).
2. Add `ruff.toml` and fix any findings that are safe.
3. Add `.claude/settings.json` (ask before `git commit` / `git push`); add `.claude/settings.local.json` and `CLAUDE.local.md` to `.gitignore`.
4. Write `supplier_graph/tests.py` for cases 1-15 of the spec; run them. Because the code already exists, these are characterization tests: each is checked to be able to fail by breaking the code one change at a time.
5. Update `CLAUDE.md` Commands and Known gaps, and `README.md`.

## Files
`requirements.txt`, `requirements-dev.txt`, `ruff.toml`, `.claude/settings.json`, `.gitignore`, `supplier_graph/tests.py`, `CLAUDE.md`, `README.md`, `docs/decisions.md`.

## Departures from the plan
- Ruff's new default rule set flagged 17 items; the rules were narrowed (D-004) and 6 unused imports were removed.
- The seed test captures output in a buffer because the command crashes on a cp1252 console (recorded in CLAUDE.md known gaps).
- Mutation check: 15 deliberate breaks, one at a time; 14 failed a test at once. The 15th (moving the webhook call inside the transaction) first survived because the mutation kept the original call too; redone properly, it failed a test.
