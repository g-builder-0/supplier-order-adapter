# Screenshots

The running app on 2026-12-30, on a freshly seeded database. Every supplier, part, price, order and account shown is invented, and each supplier's system is simulated by this app.

## The receiving desk
Status tiles filter the order lines; each line shows progress, its purchase order's status and its delivery history.

![Receiving desk](01-receiving-desk.jpg)

## Warning before an over-delivery
![Over-delivery warning](02-over-delivery-warning.jpg)

## Who else supplies this part
Other suppliers compared with the one on the order: delivery time, price and certification.

![Who else supplies this part](03-who-else-supplies.jpg)

## Cancelling a wrong delivery
A reason is required, and it is not sent to the supplier.

![Cancelling a delivery](04-cancel-a-delivery.jpg)

## The audit trail, and restoring
Nothing is erased: who recorded, cancelled and restored each delivery, when and why. A supervisor can restore.

![Delivery history with restore](05-history-and-restore.jpg)

## Employees cancel only their own
![Another person's delivery](06-cancel-only-your-own.jpg)

## Signed webhooks to suppliers
Each message is signed with HMAC-SHA256 and the signature is checked by the receiver.

![Signed webhooks](07-signed-webhooks.jpg)

## A supplier was not told
![Warning at the top of the desk](08-supplier-warning.jpg)

## Retrying a failed webhook
![Not delivered list with Resend](09-not-delivered-resend.jpg)

## Sign-in limit
![Locked user name](10-sign-in-locked.jpg)

## On a phone
<img src="11-phone.jpg" alt="The desk on a phone-width screen" width="320">

## Earlier versions of the desk
Kept as a record of how the interface developed.

| File | What it shows |
|------|---------------|
| `demo_page_after_a11y_fix.png` | The `/demo/` page after the accessibility slice: the "Partially received" and "Pending" statuses and the log hint in the darker colours that meet WCAG AA. Taken from the demo seed data, so every supplier and part shown is invented. The webhook log is empty because the capture was taken before the page's first poll finished. |
| `demo_page_polished.png` | The `/demo/` page after the visual-polish slice: card layout, status badges, the form, and the webhook log with signature badges. The first log entry is a deliberately malicious event name (`<img ... onerror=...>`) shown as plain text, which is the check that the log cannot inject markup. Suppliers and parts are invented demo data. |
| `demo_page_redesign.jpg` | The `/demo/` page after the interface redesign, at desktop width: status tiles, order lines with progress bars and "Receive" buttons, and the receiving form. All suppliers, parts and orders are invented demo data. |
