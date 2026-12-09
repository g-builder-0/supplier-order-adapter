# Slice: demo page visual polish (spec)

Status: Done

## Goal
Make the demo page look finished and easier to use: a cleaner layout, readable success and error messages instead of raw JSON, and a clearer live webhook log. All text stays at WCAG AA contrast.

## In scope
Layout and styling; a readable message after each submission (raw response kept behind a "details" toggle); log entries with a signature badge, a "new" marker, kept for 3 polls (about 6 seconds), on deliveries that arrived since the last poll, and a screen-reader announcement of new deliveries; keyboard focus styles; narrow-screen behaviour; moving the page's CSS and script into static files so the script's logic can be unit-tested.

## Out of scope
Any change to the API, models or webhook behaviour; a CSS framework or build step; new pages.

## Worked examples
Contrast rule: WCAG AA, 4.5:1 for normal text (see the previous slice). Every colour is tested against its own background where the same CSS rule sets one, otherwise against `#f6f6f6`.

Messages (new wording, authored in this slice, D-019). Input is the API response; the output follows from it:
- 201 with `quantity: 200`, `condition: good`, line now `partial`, 200 of 500 received: "Recorded 200 received (good). Order line is now Partially received: 200 of 500 received."
- 400 with `{"quantity": ["quantity must be greater than zero."]}`: "Could not record the event. quantity: quantity must be greater than zero."
- 400 with two fields, `order_line` and `quantity`: both are listed, in the order given.
- 500 with no usable body: "The server could not record the event (error 500). Try again."

Log: if deliveries 1 and 2 were already shown and the next poll returns 3, 2, 1, only delivery 3 is new (1 new). On the first load nothing is marked new.
Announcement: one new delivery `order_line.partial` with a valid signature: "New webhook delivery: order_line.partial, signature OK." Two new: "2 new webhook deliveries."

## Numbered cases
1. Every colour and background pair in `demo.css` has a contrast ratio of at least 4.5:1.
2. The page links `demo.css` and `demo.js` as static files and has no inline colour styles.
3. Status labels are still embedded from `OrderLine.Status`, every status has a CSS rule, and the log verdict badges have CSS rules.
4. `demo.js` never uses `innerHTML` (webhook content is shown as text only, so it cannot inject markup).
5. The page has a status message region (`role="status"`), an alert path for errors, and an `aria-live` announcer.
6. The page declares a viewport (narrow screens) and rendered status cells are badges showing the display label.
7. `describeResult` returns the success message for a 201.
8. `describeResult` returns the validation message for a 400, including several fields.
9. `describeResult` returns the generic message for other failures.
10. `summariseDeliveries` marks only unseen deliveries as new, and none on first load.
11. `announcement` words one, several, and invalid-signature deliveries.

## Definition of done
`python manage.py test`, `node --test "frontend_tests/*.test.js"`, `ruff check .` and `makemigrations --check` pass; each break-it check fails a test; in a browser a success, a server error message and a new delivery were seen and a before and after screenshot is in `docs/screenshots/`. Known limit: the DOM wiring in `demo.js` is checked by hand, not by automated test.
