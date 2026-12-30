# Slice: correct a delivery

Status: Done

## Goal
A warehouse employee can cancel a delivery that was recorded wrongly. The line and purchase order are worked out again, the delivery stays in the history, and the supplier is told.

## In scope
- "Cancel this delivery" on each delivery in the history window, with a required reason (D-069, D-072, D-076).
- The cancellation is its own record; the delivery is never edited or deleted (D-070).
- Line quantity and status, and purchase order status, as if that delivery had not been recorded (D-071).
- An `order_line.corrected` webhook to the supplier (D-073).
- `/admin/` can no longer delete a delivery (D-075).

## Out of scope
- Editing a delivery in place. Cancel it and record the right one.
- Undoing a cancellation (D-074).
- Returns, replacements and credits.

## Worked examples
An order line for 500, the only line on its order. Figures are addition and subtraction of good units; status follows D-024 applied to the deliveries that are left.

| # | Recorded, in order | Cancelled | Line | Order |
|---|---|---|---|---|
| A | 200 good, 300 good | the 300 | 200 of 500, partial | partial |
| B | 200 good, 300 good | both | 0 of 500, pending | open |
| C | 500 good, 200 damaged | the 200 damaged | 500 of 500, received | received |
| D | 200 good, 50 damaged, 300 good | the 300 | 200 of 500, flagged | partial |
| E | 200 good, 50 damaged | the 200 good | 0 of 500, flagged | open |

## Cases
1. Example A: line and order are worked out again, and the delivery is still stored.
2. Examples B to E.
3. The cancellation stores the reason, who and when; the history returns them, with each delivery's id.
4. A second cancellation is refused (409) and changes nothing; an unknown delivery is a 404.
5. A reason is required (400); blank does not count.
6. Cancelling needs a login.
7. The supplier gets one `order_line.corrected` with the new figures and the cancelled quantity, without the reason or any username. A supplier without a URL gets none.
8. A closed or cancelled purchase order keeps its status.
9. A repeat of a cancelled delivery's `submission_id` records nothing and says it was cancelled.
10. A failure part-way saves neither the cancellation nor the new figures.
11. `/admin/` offers no way to delete a delivery.
12. The history window marks a cancelled delivery, leaves it out of the totals, and offers no second cancel.
13. After cancelling, the desk's line, order status and counts update without reloading.
14. The webhook log words a correction as one.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and cancelling is tried in a browser at desktop and phone widths on a copy of the database.
