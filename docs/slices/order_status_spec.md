# Slice: keep purchase order status current

Status: Done

## Goal
Recording a delivery updates the purchase order's status, not only the line's. Until now an order stayed "Open" after everything on it had arrived.

## In scope
- The status is worked out from the order's lines in the same transaction as the delivery (D-047, D-048).
- The desk shows each order's status and updates it after a delivery (D-049).
- A command brings orders recorded before this change up to date (D-050).

## Out of scope
- A webhook for order status.
- Closing or cancelling an order; that stays a manual change in `/admin/`.

## Rule
| Lines | Order |
|---|---|
| Every line has at least the good units ordered | Fully received |
| Otherwise, any line has a good unit | Partially received |
| Otherwise | Open |

An order that is `closed` or `cancelled` is left as it is.

## Worked examples
An order with three lines of 500 each (invented data).

| Deliveries so far | Order |
|---|---|
| None | Open |
| 200 good on line 1 | Partially received |
| 500 damaged on line 1, nothing else | Open |
| 500 good on each line, then 200 damaged on line 3 (line 3 is Flagged) | Fully received (Graham's case) |

## Cases
1. Part of one line arriving makes the order partially received.
2. The last line completing makes it fully received, and not before.
3. Graham's case: a flagged line with all its good units does not hold the order open.
4. A damaged delivery alone leaves the order open.
5. A closed or cancelled order is not changed.
6. The response states the order's number, status and status wording.
7. `python manage.py update_order_statuses` corrects existing orders and says how many changed; a second run changes none.
8. The desk shows each line's order status, and the script updates it for every line of that order.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the desk is checked in a browser on a copy of the database.
