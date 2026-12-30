# Plan: correct a delivery

Spec: `correct_delivery_spec.md`. Decisions: D-069 to D-076.

## Steps
1. Tests first: `CorrectDeliveryTests` in `tests.py` (cases 1-11), `CorrectDeliveryOnDeskTests` in `tests_frontend.py` (cases 12, 13), Node tests (cases 9, 12, 14).
2. `models.py`: `DeliveryCancellation`, one per delivery; migration with `makemigrations`.
3. `views.py`: `DeliveryCancelView` at `POST /api/receiving-events/<id>/cancel/`; recalculation beside `_apply_receipt`; reuse the webhook queue and send.
4. `demo_views.py`: history returns `id` and `cancellation`.
5. `admin.py`: no delete on deliveries.
6. `demo.js`, `demo.css`: cancel form in the history window, row updates, log wording.
7. README, decision log.
8. Run the checks, break the code on purpose, try it in a browser on a database copy.

## Departures from the plan
- The page template changed too: the status line in the history window can take focus, so "Delivery cancelled." is announced and focused.
- The login slice's test that counts requests sending the CSRF token now expects three, not two.
- The README's advice on de-duplicating webhooks now says `event_type` with `receiving_event_id`, as a correction repeats the id.
- Breaking the code on purpose showed nothing tested that a cancelled delivery offers no second cancel; an assertion was added.
