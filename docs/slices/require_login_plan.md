# Plan: require a login to record deliveries

Spec: `require_login_spec.md`. Decisions: D-054 to D-058; D-042 is superseded.

1. Write tests: `LoginTests` in `supplier_graph/tests.py` (cases 1-6, 8), case 7 in `tests_frontend.py` and `demo.test.js`. Sign the existing tests in. Replace the D-042 test. See them fail.
2. `models.py` and a generated migration: `ReceivingEvent.received_by`.
3. `views.py`, `demo_views.py`, `urls.py`, `settings.py`: login rules.
4. `login.html`, `demo.html`, `demo.js`, `demo.css`, `admin.py`, `serializers.py`.
5. `README.md`, `docs/decisions.md`.
6. Run the checks, break the code on purpose, try it in a browser.

## Departures
- Query-count tests for the desk and webhook log rise by two: Django reads the session and the user.
