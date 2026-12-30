# Plan: delivery history per order line

Decisions: D-054, D-059 to D-062.

1. Tests first: `supplier_graph/tests.py` (cases 1-4), `supplier_graph/tests_frontend.py` (cases 6-8), `frontend_tests/demo.test.js` (cases 2 and 5).
2. `demo_views.py`: `DeliveryHistoryView`; count deliveries in the page query. `urls.py`: `demo/order-lines/<id>/deliveries/`.
3. `demo.html`, `demo.js`, `demo.css`: the button, the window, the count after a submission.
4. README: the feature and endpoint.
