# Screenshots

| File | What it shows |
|------|---------------|
| `demo_page_after_a11y_fix.png` | The `/demo/` page after the accessibility slice: the "Partially received" and "Pending" statuses and the log hint in the darker colours that meet WCAG AA. Taken from the demo seed data, so every supplier and part shown is invented. The webhook log is empty because the capture was taken before the page's first poll finished. |
| `demo_page_polished.png` | The `/demo/` page after the visual-polish slice: card layout, status badges, the form, and the webhook log with signature badges. The first log entry is a deliberately malicious event name (`<img ... onerror=...>`) shown as plain text, which is the check that the log cannot inject markup. Suppliers and parts are invented demo data. |
| `demo_page_redesign.jpg` | The `/demo/` page after the interface redesign, at desktop width: status tiles, order lines with progress bars and "Receive" buttons, and the receiving form. All suppliers, parts and orders are invented demo data. |
