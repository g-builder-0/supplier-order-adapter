# Plan: limit sign-in attempts

Spec: `sign_in_limit_spec.md`. Decisions: D-084 to D-089.

## Steps
1. Tests first: `SignInLimitTests` in `tests.py`, numbered as the spec's cases.
2. `models.py`: `SignInAttempts`, with a migration.
3. `sign_in.py`: the authentication backend that counts and locks, and the two sign-in forms that word the lock.
4. `settings.py`, `urls.py`, `admin.py`, `login.html`; the receiver gets no authentication.
5. README, decision log; checks, mutations, browser trial.

## Departures from the plan
- Breaking the code on purpose showed two checks doing one job when counting a try; one was removed.
- The sign-in tests use a quick password hasher, which took the test run from 95 seconds back to 15.
