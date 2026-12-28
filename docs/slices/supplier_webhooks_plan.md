# Plan: a webhook destination and secret for each supplier

Decisions: D-031 to D-034.

1. Tests first in `supplier_graph/tests.py` (cases 1-7) and `frontend_tests/demo.test.js` (case 6); update the tests that used the single URL.
2. `Supplier.webhook_url` and `WebhookDeliveryLog.supplier`, with a generated migration.
3. `webhooks.py`, `views.py`, `demo_views.py`, `urls.py`, `serializers.py`, `admin.py`, `seed_demo_data.py`, `demo.js`.
4. Remove `WEBHOOK_SUBSCRIBER_URL` from settings and `.env.example`; update README and `CLAUDE.md`.
5. Run the checks, break the code on purpose, try it on a copy of the database.
