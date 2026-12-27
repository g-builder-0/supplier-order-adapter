# Slice: only good units count as received

Status: Done

## Goal
A line's received quantity is what can actually be used. Damaged and mismatched units stay in the delivery history but do not count towards the order.

## In scope
- `quantity_received` adds good units only (so the webhook and demo page show good units).
- Confirm the status rule, replacing D-006.

## Out of scope
- Tracking returns, replacements or credits for damaged units.
- Recalculating lines recorded before this change (D-025).
- Changing the demo page's wording.

## Worked examples
Graham's case (D-024): 500 ordered; 200 damaged, then 500 good. The line is `received`, 500 of 500.

Following from the same rule: a damaged or mismatched delivery marks the line `flagged` when it arrives; the next good delivery sets the status from the good total.

## Cases
1. 500 ordered, 200 damaged: `flagged`, 0 of 500.
2. Then 500 good: `received`, 500 of 500, and both deliveries are in the history.
3. 500 ordered, 200 damaged, then 300 good: `partial`, 300 of 500 (0 + 300 < 500).
4. A mismatched delivery does not count either.
5. 10 ordered, 10 good, then 3 damaged: `flagged`, 10 of 10.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass and the case is tried on the demo page.
