# Slice: interface redesign

Status: Done

## Goal
Make the demo page attractive and quick to use: see at a glance what is outstanding, and record a delivery in as few steps as possible.

## In scope
- Status summary tiles that also filter the order lines, and a search box.
- A progress bar and a "Receive" button on every line.
- A form that shows what is outstanding, fills in that quantity, offers the three conditions as visible choices and explains what each does.
- A webhook log that says what happened in words, and keeps an opened payload open while it refreshes.
- Two columns on wide screens; each order line becomes a card on phones.

## Out of scope
- Any change to the API, the data model or the receiving rule.
- New dependencies, a build step, dark mode.

## Worked examples (arithmetic)
- 500 ordered, 200 received: outstanding 500 - 200 = 300.
- 500 ordered, 700 received: outstanding 0 (never negative).
- Lines with statuses pending, pending, flagged: counts all 3, pending 2, partial 0, received 0, flagged 1.

## Cases
1. `outstanding` follows the examples above.
2. A line matches when the chosen status is `all` or its own, and its text contains the search words, ignoring case.
3. `countByStatus` follows the example above.
4. `deliveryHeadline` turns payload data into "PO-1 · SKU-1: 200 of 500 received (delivery: good)", and returns "" for a payload without it.
5. Each condition has a one-sentence hint stating whether it counts towards the order.
6. The page shows a count per status, and for each line a progress bar (value received, maximum ordered) and a "Receive" button naming the line.
7. The form offers the conditions as radio buttons, with a search box and an outstanding summary on the page.
8. The stylesheet lays lines out as cards on narrow screens and keeps `hidden` elements hidden.
9. The log's heading reads "Webhooks to suppliers (simulated)", with a line saying they are received by a stand-in subscriber inside this app, not by a real supplier.

The earlier front-end cases (contrast, no `innerHTML`, message regions, status labels) still apply.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the page is checked in a browser at desktop and phone width, including by keyboard.
