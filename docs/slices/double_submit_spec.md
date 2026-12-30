# Slice: a delivery submitted twice counts once

Status: Done

## Goal
A delivery that is sent again, after a double press or a lost answer, is recorded once.

## In scope
- Each submission carries a one-off id, saved with the delivery (D-065).
- A repeat of an id returns the delivery already recorded (D-066).
- The desk keeps the id until the server gives a definite answer (D-068).

## Out of scope
- Spotting the same delivery entered as two separate submissions, for example by two people.
- Undoing deliveries already counted twice.

## Worked example
An order line for 500 washers; a truck brings 200.

| Sent | Line | History entries | Webhooks |
|---|---|---|---|
| id A, 200 good | 200 of 500 | 1 | 1 |
| id A, 200 good again | 200 of 500 | 1 | 1 |
| id B, 200 good | 400 of 500 (200 + 200) | 2 | 2 |

## Cases
1. A repeat answers 200 with `"duplicate": true` and changes nothing: no delivery, no units, no webhook.
2. A new id is a new delivery.
3. Without an id, the API behaves as before (D-067).
4. An id reused for different details is refused (400) and nothing changes.
5. An id that is not a UUID is refused (400).
6. The database itself refuses the repeat, so two copies arriving at once record one.
7. The desk sends the same id when the same details are submitted again after no definite answer, and a new one otherwise.
8. The desk says when a delivery was already recorded, and when it cannot tell whether it was.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and a lost answer followed by a resubmission is tried in a browser on a copy of the database.
