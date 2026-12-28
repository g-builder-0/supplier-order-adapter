# Slice: record and retry supplier webhooks

Status: Done

## Goal
A webhook that does not reach its supplier is kept, shown at the receiving desk and can be sent again. The suppliers and their receivers are simulated.

## In scope
- A record of every webhook addressed to a supplier, saved in the same transaction as the delivery it reports.
- A "Not delivered" list on the demo page with a "Resend" button.
- A command, `python manage.py retry_webhooks`, that resends everything not delivered.

## Out of scope
- A background worker, timed backoff or a limit on attempts.
- Records for suppliers with no webhook URL (they are sent nothing, D-033).
- Login or permissions.

## Worked examples
| What happens | Record afterwards |
|---|---|
| Supplier's system answers 200 | delivered, 1 attempt, not listed |
| Supplier's system answers 500 | failed, 1 attempt, listed |
| Supplier's system cannot be reached | failed, 1 attempt, listed |
| That failed one is resent and answers 200 | delivered, 2 attempts, not listed |
| The supplier has no URL | no record |

## Cases
1. A send answered with 2xx is recorded as delivered.
2. An error answer or no answer is recorded as failed, with a plain-language reason. The delivery is still recorded.
3. The record already exists, as pending, when the send starts, and the send is outside the transaction.
4. No URL, no record.
5. Resending sends the same body, signed, to the supplier's current URL, and updates the record. A delivered one cannot be resent.
6. The command resends failed and pending records, not delivered ones, and reports the result.
7. The page lists what was not delivered, with a Resend button.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and a failure and resend are tried in a browser.
