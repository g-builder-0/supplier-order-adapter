# Slice: warn when a supplier has not been told

Status: Done

## Goal
Anyone at the desk sees at once when a supplier's system did not get an update, and whether anything is still trying.

## In scope
- A warning at the top of the desk naming the suppliers and counting the updates (D-090).
- Saying whether automatic retries are running (D-091).

## Out of scope
- Email or other alerts away from the desk, and starting the retry loop automatically.
- Suppliers with no webhook URL: nothing is recorded for them.

## Worked examples
| Undelivered | Retries | The warning says |
|---|---|---|
| none | either | nothing |
| Acme: 1 gave up, 1 failed | running | Acme has not been told about 2 changes. 1 gave up and needs a person. 1 will be retried automatically. |
| Acme: 1 failed; Titan: 2 failed | not running | Acme and Titan have not been told about 3 changes. Automatic retries are not running: run "python manage.py retry_webhooks --watch", or use Resend. |

## Cases
1. Given-up and failed updates are counted; delivered ones are not.
2. An update never sent counts once it is over 60 seconds old, as does a send that stopped part-way; one being sent now does not.
3. Retries count as running for 2 minutes after the loop's last sign of life; only `--watch` gives one.
4. The loop gives a sign of life before each send, so a slow pass still counts as running.
5. The warning needs a login.
6. The wording follows the examples.
7. The desk shows the warning at the top, with a link to the list that has Resend.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the warning is checked in a browser on a copy of the database.
