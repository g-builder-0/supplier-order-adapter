# Plan: cancel only your own deliveries

Spec: `own_cancel_spec.md`. Decisions: D-081 to D-083.

## Steps
1. Tests first: `OwnCancelTests` in `tests.py` (cases 1-5), Node test and a wiring check (case 6).
2. `models.py`: `ReceivingEvent.may_be_cancelled_by(user)`, the one place the rule is written.
3. `views.py`: refuse the cancel; `demo_views.py`: history adds `can_cancel`.
4. `demo.js`: button or explanation; refusal message.
5. README and decision log; checks, mutations, browser trial.

## Departures from the plan
None yet.
