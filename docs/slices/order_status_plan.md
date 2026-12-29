# Plan: keep purchase order status current

Spec: `order_status_spec.md`. Decisions: D-047 to D-050, building on D-024.

1. Write tests: `supplier_graph/tests.py` (cases 1-7), `supplier_graph/tests_frontend.py` (case 8). See them fail.
2. `supplier_graph/order_status.py`: the rule, in one place.
3. `supplier_graph/views.py`: call it inside the transaction; add `purchase_order` to the response.
4. `supplier_graph/management/commands/update_order_statuses.py`.
5. `templates/supplier_graph/demo.html`, `static/supplier_graph/demo.js`: show and update the status.
6. `README.md`, `docs/decisions.md`.
7. Run the checks, break the code on purpose, look at the desk.

## Departures
- The order status was first shown beside the order number. It made each row wrap badly, so it has its own line.
