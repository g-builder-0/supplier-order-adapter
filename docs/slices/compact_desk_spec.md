# Slice: a more compact desk

Status: Done

## Goal
Show more order lines on one screen, keeping the desk's colours, wording and style.

## Scope
In: header, status tiles, order-line rows, column widths, the supplier warning's height.
Out: grouping by purchase order, barcode scanning, new colours, the sign-in page.

## Worked example
A 1280 × 860 window, seven seeded order lines, measured in the browser. Before the change three lines are fully visible (two with the supplier warning showing), each 129 to 148 px tall.

## Cases
1. At 1280 × 860 at least six lines are fully visible, and at least five with the warning showing (D-095).
2. The purchase order's status and "Who else supplies this?" share one row.
3. The received count and "Delivery history" share one row.
4. The two row buttons are at least 24 px tall (WCAG 2.2 AA, target size), and 44 px on a phone.
5. On a phone-width screen the page does not scroll sideways.
6. No wording changes.

## Definition of done
The full suite, the front-end tests, `ruff check .` and the migration check pass; cases 1 and 5 are measured in the running app.

Measured after the change: rows are 83 px tall; seven lines are fully visible, six with the warning showing. At 1024 px wide rows are 140 to 183 px (244 to 268 before). The phone layout does not scroll sideways.
