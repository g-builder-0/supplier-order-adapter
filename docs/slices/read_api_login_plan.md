# Plan: require a login for supplier information

Decisions: D-063.

1. Tests: `SupplierInfoLoginTests` in `supplier_graph/tests.py` (cases 1-4); `KnowledgeGraphTests` signs in without extra queries, so its query counts still hold; `frontend_tests/demo.test.js` (case 5).
2. `supplier_graph/views.py`: session authentication and `IsAuthenticated` on both views.
3. `supplier_graph/static/supplier_graph/demo.js`: a `suppliersError` message helper.
4. `README.md`: endpoint table and known limitations.
