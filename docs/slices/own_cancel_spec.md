# Slice: cancel only your own deliveries

Status: Done

## Goal
An employee can cancel only the deliveries they recorded; a supervisor can cancel anyone's. This stops one employee undoing another's work.

## In scope
- The rule on `POST /api/receiving-events/<id>/cancel/` (D-081, D-082).
- The history window offers "Cancel this delivery" only to those who may, and otherwise says who can (D-083).

## Out of scope
- Other roles or limits on recording a delivery. Restore is already supervisor only (D-077).

## Worked examples
Alex and Sam are employees; Jordan is a supervisor (staff account).

| Delivery recorded by | Alex | Sam | Jordan |
|---|---|---|---|
| Alex | can cancel | cannot | can |
| nobody (from before logins) | cannot | cannot | can |

## Cases
1. An employee cancels their own delivery.
2. An employee is refused (403, with the reason) on another's, and nothing changes or is sent.
3. A supervisor cancels anyone's.
4. A delivery with no recorder can be cancelled by a supervisor only.
5. The history says, for each delivery, whether this account may cancel it.
6. The window shows the button or who can cancel, and a refusal is not reported as being signed out.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the window is checked in a browser as an employee on a copy of the database.
