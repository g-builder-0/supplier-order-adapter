# Slice: fixes from the project audit (plan)

Decisions: D-098 to D-101.

## Steps
1. Tests in `supplier_graph/tests.py`, seen failing (cases 1 to 5).
2. `webhooks.py`: `allow_redirects=False`, delivered only on 2xx, safe and capped `Retry-After`.
3. `serializers.py`: largest quantity.
4. `requirements.txt`: Django 6.1.4; install it in `.venv`.
5. README, domain primer, decision log.
6. All checks; try each bug against the running app.

## Departures
None.
