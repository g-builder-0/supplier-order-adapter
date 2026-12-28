# Plan: lost updates

Spec: `lost_updates_spec.md`. Decision: D-038.

1. Test first: `ConcurrentDeliveryTests` in `supplier_graph/tests.py` (cases 1 and 2). It saves the other delivery between the view's read and its write, so it does not depend on thread timing.
2. `views.py`: add with `F()` in the database, re-read, then save only the status.
3. A two-thread trial on a scratch database, before and after.
4. `docs/decisions.md`.
