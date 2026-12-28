# Spec: deliveries recorded at the same time lose no units

Status: Done

## Goal
Two receiving events for one order line, recorded at the same moment, both count. Before this slice the second could overwrite the first, because the line's total was added up from a copy read before the transaction.

## Scope
In: how `quantity_received` is updated. Out: the same delivery being submitted twice.

## Worked example (arithmetic)
500 ordered, 0 received. Another delivery of 100 good units is saved after this request has read the line. This request records 100 good units. Total: 0 + 100 + 100 = 200.

## Cases
1. Good delivery: total 200, status `partial`, and the webhook says 200.
2. Damaged delivery in the same position: total stays 100 (not overwritten with 0), status `flagged`.

## Done when
The four definition-of-done commands pass.
