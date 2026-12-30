# Plan: a delivery submitted twice counts once

Decisions: D-064 to D-068.

1. Tests first: `supplier_graph/tests.py` (cases 1-6; case 6 rests on the unique column, which case 1 exercises), `frontend_tests/demo.test.js` (cases 7-8), `supplier_graph/tests_frontend.py` (wiring).
2. `models.py`: `ReceivingEvent.submission_id` (unique, optional); migration from `makemigrations`.
3. `serializers.py`, `views.py`: accept the id; answer repeats.
4. `demo.js`: id per submission, messages.
5. README: endpoint and known limitations.
