# Slice: automatic webhook retries with backoff

Status: Done

## Goal
Undelivered webhooks are retried without anyone clicking, less often each time, and are handed to a person when retrying will not help. The suppliers and their receivers are simulated.

## In scope
- `python manage.py retry_webhooks --watch`: a pass over the webhooks that are due, a 30 second wait after the pass ends, repeat. Run in its own terminal beside the server.
- A claim (`sending`) taken before every send: first send, loop and Resend button.
- Backoff, a give-up state, and `Retry-After`.

## Out of scope
- A task queue or any new library.
- Emailing or otherwise alerting a person.
- Starting the loop automatically with the server.

## Worked examples
| What happens | Status | Next try |
|---|---|---|
| 1st attempt fails | failed | 30 seconds later |
| 2nd attempt fails | failed | 2 minutes later |
| 3rd attempt fails | failed | 10 minutes later |
| 4th and later attempts fail | failed | 1 hour later |
| A failure 24 hours or more after the webhook was created | given up | none |
| Answer 400, 401, 403, 404 or 410 | given up | none |
| Answer 429 with `Retry-After: 300` after the 1st attempt | failed | 300 seconds later |
| Claimed 60 seconds ago or more, still `sending` | may be claimed again | now |

## Cases
1. A failure schedules the next try as in the table.
2. The loop sends only what is due: not early ones, delivered ones or given-up ones.
3. Only one of two claims on the same webhook succeeds; the loser sends nothing.
4. The first send claims too.
5. A claim expires after 60 seconds.
6. A hopeless answer or an old webhook is given up.
7. The longer of `Retry-After` (in seconds) and the schedule is used.
8. Resend works on failed and given-up webhooks before they are due, and says "This one is already being sent." for a claimed one.
9. The desk lists given-up webhooks as needing a person, and shows when a failed one is next tried.
10. A pass finishes before the 30 second wait starts, and an error on one webhook does not stop the loop.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the loop is watched delivering a webhook after its supplier comes back.
