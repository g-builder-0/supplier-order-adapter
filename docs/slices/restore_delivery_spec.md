# Slice: restore a cancelled delivery

Status: Done

## Goal
A supervisor can see who cancelled a delivery, when and why, and restore it if the cancellation was a mistake.

## In scope
- "Restore" on a cancelled delivery, for supervisors: accounts with Django's staff status (D-077, D-078).
- Every cancellation and restore stays on record; a restored delivery can be cancelled again (D-079).
- The supplier is told the corrected figures (D-080).

## Out of scope
- Limiting who may cancel (the roles slice).

## Worked examples
An order line for 500, the only line on its order. Sums are good units; status follows D-024.

| Step | Line | Order |
|---|---|---|
| Record 200 good, then 300 good | 500 of 500, received | received |
| Cancel the 300 | 200 of 500, partial | partial |
| Restore it | 500 of 500, received (200 + 300) | received |

With 200 good then 50 damaged, cancelling the damaged one gives partial; restoring it gives flagged again, still 200 of 500.

## Cases
1. The example: line and order are worked out again.
2. Restoring a damaged delivery flags the line again.
3. The history keeps who cancelled, why and when, and who restored and when, for every time.
4. Only supervisors can restore (403); a login is needed.
5. A delivery that is not cancelled cannot be restored (409); an unknown one is a 404.
6. The supplier gets one `order_line.corrected` with the restored quantity and no usernames or reason.
7. A repeat of a restored delivery's `submission_id` is an ordinary repeat, not a cancelled one.
8. The window shows Restore only to supervisors, and the log words a restore as one.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and restoring is tried in a browser on a copy of the database.
