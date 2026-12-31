# Slice: fixes from the project audit (spec)

Status: Done

## Goal
Fix the three bugs the audit reproduced (a supplier's `Retry-After` header can crash sending, redirects count as delivered, a delivery's quantity has no upper limit) and move Django from 6.1.2 to 6.1.4.

## In scope
- Reading `Retry-After` safely, with a longest wait.
- Treating only a 2xx answer as delivered.
- A largest quantity for one delivery.
- The Django upgrade.

## Out of scope
The audit's smaller findings, its out-of-date documents and its deployment-only findings.

## Worked examples
Times are after a first failed attempt, whose normal wait is 30 seconds (D-044). 24 hours = 86,400 seconds, when a webhook is given up anyway.

| Supplier answers | Result |
|---|---|
| 429, `Retry-After: 300` | retried after 300 s |
| 503, `Retry-After: 1000000000` | retried after 86,400 s |
| 503, `Retry-After: 99999999999999999999` | retried after 86,400 s |
| 503, `Retry-After: ²` (or any text that is not plain digits) | retried after 30 s |
| 301, 302, 303, 307 or 308 with a new address | nothing sent to the new address; `failed`, "The supplier's system redirected to another address (error 302). Check its webhook URL." |

| Quantity in one delivery | Result |
|---|---|
| 1,000,000 | recorded |
| 1,000,001 | 400, "Enter 1,000,000 units or fewer for one delivery."; nothing recorded |

## Cases
1. A huge `Retry-After` waits 24 hours.
2. An unreadable `Retry-After` is ignored.
3. A redirect is not followed, is not counted as delivered, and is retried on the normal schedule.
4. The largest quantity is recorded.
5. One more than that is refused and changes nothing.

## Definition of done
The four commands in `CLAUDE.md` pass with Django 6.1.4, and the three bugs no longer reproduce against the running app.
