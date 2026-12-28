# Plan: webhook retries

Spec: `webhook_retries_spec.md`. Decisions: D-039 to D-041.

1. Tests first: `supplier_graph/tests.py` (cases 1-6), `supplier_graph/tests_frontend.py` and `frontend_tests/demo.test.js` (case 7).
2. `models.py` and a generated migration: `OutboundWebhook`.
3. `webhooks.py`: `dispatch_event` returns why a send failed; `send_outbound` records the result.
4. `views.py`: save the record inside the transaction, send after it.
5. `demo_views.py`, `urls.py`: list and resend. `management/commands/retry_webhooks.py`.
6. `demo.html`, `demo.js`, `demo.css`: the list. `README.md`.
7. Break-it checks, then a browser trial on a copy of the database.
