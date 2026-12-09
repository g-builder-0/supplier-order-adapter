# Slice: demo page accessibility and status labels (plan)

Relies on: D-005, D-012, D-013, D-014.

## Steps
1. Write `supplier_graph/tests_frontend.py` for cases 1-6; run it and confirm cases 1-5 fail for the right reasons (case 6 describes current behaviour and should already pass).
2. `demo_views.py`: add `status_labels` (from `OrderLine.Status.choices`) to the page context.
3. `demo.html`: darker colours for `.status-pending` and `.status-partial`; a `.hint` class (colour in the style block) replacing the inline style; embed labels with `json_script`; script uses them.
4. Run the full checks. Break the code one change at a time and confirm a test fails each time.
5. Run the server, submit a receiving event in the browser, check the label and contrast by eye, save a screenshot to `docs/screenshots/` with a README.
6. Update CLAUDE.md conventions, README and the decision log.

## Files
`supplier_graph/tests_frontend.py`, `supplier_graph/demo_views.py`, `templates/supplier_graph/demo.html`, `docs/screenshots/*`, `CLAUDE.md`, `README.md`, `docs/decisions.md`.

## Departures from the plan
- Earlier I said status was shown by colour alone. Checking the page showed every status already carries a text label, so no icon was added (D-013). The real defect was the script writing the raw value `partial` after a submission.
- Break-it check: 9 deliberate breaks, all failed a test.
- The screenshot was taken with headless Edge; the webhook log was still empty at capture time.
- The demo database was backed up before the browser check and restored afterwards.
