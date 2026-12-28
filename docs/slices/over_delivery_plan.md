# Plan: over-delivery warning

Spec: `over_delivery_spec.md`. Decisions: D-035 to D-037.

1. Tests first: `supplier_graph/tests.py` (cases 1 and 4, page load), `supplier_graph/tests_frontend.py` (the dialog is in the page), `frontend_tests/demo.test.js` (cases 2, 4 and 5 helpers).
2. `models.py`: `OrderLine.quantity_over`. `views.py`: send it.
3. `demo.html`, `demo.js`, `demo.css`: the mark, the message, the log wording and a native `<dialog>`.
4. `README.md`: features and limitations.
5. Break-it checks, then a browser trial on a copy of the database (cases 3 and 4).
