# Plan: restore a cancelled delivery

Decisions: D-077 to D-080.

1. Tests first: `tests.py` (cases 1-7), `tests_frontend.py` and Node tests (case 8).
2. `models.py`: a delivery may have several cancellations, at most one not restored; `restored_at`, `restored_by`; migration.
3. `views.py`: `DeliveryRestoreView`; share the line recalculation with cancel.
4. `demo_views.py`: history returns every cancellation and whether the reader may restore.
5. `demo.js`, `demo.css`: the Restore button and the record of each cancellation.
6. README.
