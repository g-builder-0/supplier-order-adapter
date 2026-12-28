# Plan: automatic webhook retries

Spec: `auto_retry_spec.md`. Decisions: D-043 to D-046.

1. Tests first in `supplier_graph/tests.py` (cases 1-8, 10, with the clock and `sleep` mocked), `tests_frontend.py` and `frontend_tests/demo.test.js` (case 9).
2. `models.py` and a generated migration: statuses `sending` and `given_up`; fields `claimed_at` and `next_attempt_at`.
3. `webhooks.py`: the schedule in one place; `claim(record)` as a single conditional update; the send result carries the status code and `Retry-After`.
4. `views.py`, `demo_views.py`: claim before sending.
5. `retry_webhooks.py`: one pass over due webhooks, plus `--watch`.
6. `demo.js`, `demo.html`: next try and given-up wording. `README.md`.
7. Break-it checks, then a trial on a copy of the database.

Existing `failed` and `pending` rows have no `next_attempt_at` and count as due. Without `--watch` the command makes one pass over due webhooks, no longer over every undelivered one.
