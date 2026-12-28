# Slice: warn about over-delivery and tell the supplier

Status: Done

## Goal
The person at the receiving desk is warned before recording more good units than were ordered, and the supplier's webhook states how many are over. The suppliers and their receivers are simulated.

## In scope
- A `quantity_over` field in every `order_line.*` webhook.
- A confirmation on the demo page before an over-delivery is recorded.
- The number over shown on the order line, in the result message and in the webhook log.

## Out of scope
- Blocking over-delivery, or any change to the line's status.
- Allowed tolerances (the app holds no contract terms).
- Deciding whether extras are kept, returned or paid for.
- A warning from the API itself: `POST /api/receiving-events/` accepts over-delivery as before.

## Worked examples
`quantity_over` is good units received minus units ordered, never below 0.

| Ordered | Received before | Delivery | Warns first | Received after | `quantity_over` |
|---|---|---|---|---|---|
| 500 | 0 | 700 good | yes | 700 | 200 |
| 500 | 300 | 200 good | no | 500 | 0 |
| 500 | 500 | 1 good | yes | 501 | 1 |
| 500 | 0 | 700 damaged | no | 0 | 0 |
| 500 | 700 | 50 damaged | no | 700 | 200 |

The warning for the first row reads: "This makes 700 received of 500 ordered, 200 over. Record it anyway?"

## Cases
1. The webhook's `quantity_over` matches each worked example.
2. The page warns, with that wording, only where the table says so.
3. Cancelling (button or Escape) records nothing; confirming records the delivery.
4. A line that is over shows "<n> over" when the page loads and after a delivery; other lines show nothing.
5. The result message and the webhook log line say how many are over.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the warning is tried in a browser.
