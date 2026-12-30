# Plan: warn when a supplier has not been told

Spec: `supplier_warning_spec.md`. Decisions: D-090 to D-092.

## Steps
1. Tests first: `SupplierWarningTests`, a page check and a Node test.
2. `models.py`: `RetryHeartbeat`, with a migration; `webhooks.py` records and reads it.
3. `retry_webhooks.py` beats in `--watch`; `demo_views.py` adds `GET /api/demo/delivery-warning/`.
4. `demo.html`, `demo.js`, `demo.css`: the warning.
5. README, decision log; checks, mutations, browser trial.

## Departures from the plan
- Breaking the code on purpose showed nothing tested that the warning is shown and hidden; an assertion was added.
