# Slice: demo page visual polish (plan)

Relies on: D-012, D-013, D-014, D-015 to D-020.

## Steps
1. Update `supplier_graph/tests_frontend.py` for the static files and new markup (cases 1-6); write `frontend_tests/demo.test.js` (cases 7-11). Run both; confirm they fail for the right reasons.
2. Create `supplier_graph/static/supplier_graph/demo.css` and `demo.js` (pure helpers `describeResult`, `summariseDeliveries`, `announcement`, plus DOM wiring that only runs in a browser).
3. Rewrite `templates/supplier_graph/demo.html` to use them (keeps the `json_script` labels).
4. Run all checks; add the Node step to CI and the Commands in `CLAUDE.md`.
5. Break-it checks (CSS colours, JS helpers, `innerHTML`, markup), one change at a time.
6. Run the app in a browser: success message, server error message, new-delivery marker, keyboard focus, narrow window; save a screenshot.
7. Update README, decision log, screenshots README.

## Files
`supplier_graph/static/supplier_graph/demo.css`, `supplier_graph/static/supplier_graph/demo.js`, `frontend_tests/demo.test.js`, `templates/supplier_graph/demo.html`, `supplier_graph/tests_frontend.py`, `.github/workflows/ci.yml`, `CLAUDE.md`, `README.md`, `docs/decisions.md`, `docs/screenshots/*`.

## Departures from the plan
- The "new" marker first lasted one poll (2 s), which the browser check showed was too short to notice; it now lasts 3 polls (D-020 updated).
- Two of my own checks were too naive on the first run (a comment containing the banned word; the alert check) and were corrected, not the code under test.
- Break-it check: 19 deliberate breaks across CSS, script and template, all failed a Python or Node test.
- A narrow-window headless screenshot was cropped by the browser's minimum width, so narrow layout was checked in the in-app browser at 375 px instead (no sideways page scroll; the table scrolls inside its card). No narrow screenshot is kept.
- An injected `<img onerror>` event type posted to the receiver showed as literal text and did not run. The demo database was backed up and restored after the browser checks.
