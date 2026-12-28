# Plan: admin session

Spec: `admin_session_spec.md`. Decision: D-042.

1. Test first: `supplier_graph/tests.py` (case 1).
2. `views.py`: no authentication classes on the receiving view.
3. Check against a running server with a test admin on a copy of the database.
