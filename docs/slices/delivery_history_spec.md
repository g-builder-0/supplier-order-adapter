# Slice: delivery history per order line

Status: Done

## Goal
A warehouse employee can see, from any order line, every delivery recorded against it, so they can tell how the line reached its figures.

## In scope
- A "Delivery history (N)" button on each line with deliveries; "No deliveries yet" otherwise (D-059).
- A window listing each delivery: date and time, quantity, condition, note to supplier, who recorded it; newest first, with totals by condition (D-060, D-061).

## Out of scope
- Changing or deleting a delivery (the record is append-only).

## Worked examples
An order line for 1000. Totals are addition.

| Order recorded | Quantity | Condition | Note |
|---|---|---|---|
| 1st | 200 | Damaged | Crushed box |
| 2nd | 500 | Good | |
| 3rd | 300 | Good | |

The window lists 3rd, 2nd, 1st, and says `Good: 800. Damaged: 200.` (500 + 300 = 800). The line shows 800 of 1000.

## Cases
1. The history returns that line's deliveries only, newest first, with quantity, condition, note, time and username.
2. A delivery from before logins has no name; the window says it was recorded before sign-ins were required.
3. A line with no deliveries returns an empty list; an unknown line is a 404.
4. The history needs a login (403 without one).
5. Totals by condition as in the example; a condition with no units is left out.
6. Each line shows its number of deliveries, without a query per line.
7. The count goes up when a delivery is recorded from the desk, without reloading.
8. The window can be closed with a button or Escape, and says when it cannot load or the sign-in has ended.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the window is checked in a browser at desktop and phone widths on a copy of the database.
