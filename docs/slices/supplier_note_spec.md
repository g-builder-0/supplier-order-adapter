# Slice: supplier note in the webhook

Status: Done

## Goal
The note entered with a delivery is meant for the supplier. Name it `supplier_note` so whoever types it knows that, and include it in the `order_line.*` webhook. In this demo the webhook only reaches the app's own stand-in receiver; no real supplier is contacted.

## In scope
- Rename `ReceivingEvent.note` to `supplier_note` (database, API, demo form).
- Add `supplier_note` to the webhook's `data`.

## Out of scope
- Sending anything to a real supplier.
- A separate internal note.
- The receiving status rule (D-006).

## Worked examples
10 ordered; 3 damaged with `supplier_note` "Crushed corner". The webhook `data` holds `"supplier_note": "Crushed corner"`. With no note it holds `"supplier_note": ""`.

## Cases
1. The webhook data includes the note exactly as entered.
2. With no note, the webhook data includes an empty string.
3. The API stores the note and returns it as `supplier_note`.
4. The demo form field is named `supplier_note`, labelled "Note to supplier", and the script sends it under that name.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass and a note submitted on the demo page appears in the webhook log.
