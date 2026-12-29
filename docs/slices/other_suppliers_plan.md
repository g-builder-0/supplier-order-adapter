# Plan: who else supplies this part

Spec: `other_suppliers_spec.md`. Decisions: D-051 to D-053.

1. Write tests: `supplier_graph/tests_frontend.py` (cases 1, 2, 6), `frontend_tests/demo.test.js` (cases 3-5). See them fail.
2. `demo_views.py`: count other suppliers per line in one query.
3. `demo.html`, `demo.js`, `demo.css`: the button and the window. Data comes from the existing `/api/parts/<sku>/suppliers/`.
4. `README.md`, `docs/decisions.md`.
5. Run the checks, break the code on purpose, look at it in a browser.
