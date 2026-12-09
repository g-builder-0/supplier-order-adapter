# Slice: test baseline (spec)

Status: Done

## Goal
Give the inherited, previously untested code a regression suite so later slices can change it safely. These tests describe what the code does today; they do not add features.

## In scope
Receiving events, webhook signing and dispatch, the demo webhook receiver, the two knowledge-graph endpoints, the seed command, the demo page.

## Out of scope
Authentication, retries, subscriber registration, any behaviour change.

## Worked examples
Expected values come from arithmetic below, the README's seed counts, or the HMAC-SHA256 rule computed independently in the test. The receiving status rule is the one stated in `views.py` (`_apply_receipt`); it was flagged there as "not specified in the build plan", so it is Graham-unconfirmed (see D-006).

- Line ordered 10. Receive 4 good: received 4, status `partial`. Then receive 6 good: received 10, status `received`.
- Line ordered 10. Receive 12 good: received 12, status `received` (12 >= 10).
- Line ordered 10. Receive 3 damaged: received 3, status `flagged`. Same for 3 mismatched.
- Seed (README): 5 suppliers, 10 parts, 21 supplier-part rows, 3 purchase orders; a second run adds nothing.

## Numbered cases
1. Partial then full receipt gives `partial` then `received`, with quantities 4 and 10.
2. Over-receipt (12 of 10) gives `received`.
3. Damaged and mismatched receipts give `flagged`.
4. Quantity 0 is rejected with 400 and records no event.
5. Unknown order line is rejected with 400 and records no event.
6. A webhook is dispatched with the status event type and is called outside a database transaction.
7. (Dropped: a `pending` line cannot be produced through the API, so there is nothing to test.)
8. `generate_signature` equals an independent HMAC-SHA256 over key-sorted JSON, and ignores key order.
9. `dispatch_event` does nothing when no subscriber URL is set; sends the signature and event headers when set; swallows a network error.
10. The receiver reports a valid signature as valid and a tampered body as invalid, and logs both.
11. Part suppliers are ordered by lead time, `exclude_supplier` removes one, unknown SKU gives 404, and the query count is 2.
12. Supplier certifications list one row per part ordered by SKU, unknown supplier gives 404, query count is 2.
13. Unit price comes back as the exact decimal that was stored.
14. Seed command creates the README counts and is idempotent.
15. `/demo/` returns 200.

## Definition of done
`python manage.py test` passes with the cases above, `ruff check .` passes, `makemigrations --check` reports no changes.
