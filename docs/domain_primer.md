# Domain primer

The words this project uses, and the rules behind them. All suppliers, parts, prices and orders in the demo are invented, and every supplier's system is simulated by this app.

## The things

| Word | Meaning | In code |
|---|---|---|
| Supplier | A company that provides parts. | `Supplier` |
| Part | A component or material, identified by its SKU (stock keeping unit). | `Part` |
| Supplier part | The terms on which one supplier provides one part: lead time, certification and price. A part can have several, which is how "who else supplies this?" is answered. | `SupplierPart` |
| Purchase order (PO) | What was ordered from one supplier, as one or more lines. | `PurchaseOrder` |
| Order line | One part and quantity on a purchase order. | `OrderLine` |
| Delivery (receiving event) | A record that some units arrived against a line, in a stated condition. It is never edited or deleted. | `ReceivingEvent` |
| Cancellation | A record that a delivery was entered wrongly. A supervisor can restore it. | `DeliveryCancellation` |
| Supervisor | An account with Django's staff status. | |
| Webhook | A signed message this app sends to a supplier's system when a line changes. | `OutboundWebhook` |

## Receiving

- A delivery is **good**, **damaged** or **mismatched** (the wrong item).
- One delivery records at most 1,000,000 units.
- Only good units count as received. A damaged or mismatched delivery adds nothing and flags the line.
- **Over-delivery** is more good units than were ordered. It is accepted, after a warning on the desk.

| Line status | Meaning |
|---|---|
| Pending | Nothing received. |
| Partially received | Some good units, fewer than ordered. |
| Received | At least as many good units as ordered. |
| Flagged / discrepancy | The latest delivery that still counts was damaged or mismatched. |

Example: a line for 500 takes 200 good units (partially received, 200 of 500), then 20 damaged (flagged, still 200), then 300 good (received, 500 of 500).

A purchase order is **open** until a line has good units, **partially received** after that, and **fully received** once every line has its good units, even if a line is flagged. **Closed** and **cancelled** orders are set by a person and left alone.

## Correcting a mistake

- An employee can cancel a delivery they recorded; a supervisor can cancel anyone's. A reason is required.
- A cancelled delivery stays in the history and stops counting. The line and order are worked out again.
- A supervisor can restore it. Every cancellation and restore stays on record.
- A delivery submitted twice, for example after a lost connection, is counted once.

## Telling the supplier

| Event | Sent when |
|---|---|
| `order_line.partial` | A delivery leaves the line partially received. |
| `order_line.received` | A delivery leaves the line received. |
| `order_line.flagged` | A damaged or mismatched delivery is recorded. |
| `order_line.corrected` | A delivery is cancelled or restored. |

- Each webhook is **signed** with a secret for that supplier (HMAC-SHA256), so the receiver can check who sent it and that it was not changed.
- A webhook is sent after the delivery is saved. One that does not arrive is **retried** with growing waits, and **given up** when retrying will not help.
