# Slice: who else supplies this part

Status: Done

## Goal
A warehouse employee can see, from any order line, which other suppliers provide the part and how they compare with the one on the order, without knowing any supplier terms in advance.

## In scope
- A "Who else supplies this?" button on each line, with the number of other suppliers (D-051).
- A window listing them against the current supplier, sortable by soonest delivery or lowest price (D-052, D-053).

## Out of scope
- Placing or changing an order.

## Worked examples
Terms from `seed_demo_data` (invented). Differences are subtraction.

| On the order | Other supplier | Delivery | Price |
|---|---|---|---|
| Acme, washer, 4 days, $0.06 | Summit, 3 days, $0.05 | 1 day sooner | $0.01 less each |
| Acme, M8 bolt, 5 days, $0.42 | Titan, 12 days, $0.38 | 7 days later | $0.04 less each |
| Acme, M8 bolt, 5 days, $0.42 | Precision, 18 days, $0.95 | 13 days later | $0.53 more each |

With Precision on the order, soonest first is Acme, Titan; lowest price first is Titan, Acme.

## Cases
1. Each line shows how many other suppliers its part has, without a query per line.
2. A part with no other supplier says so, with no button.
3. Differences are worded as in the table; equal terms say "Same delivery time" and "Same price".
4. A missing price says so, has no comparison and sorts last by price.
5. Sorting by delivery and by price; ties go to the other measure, then the name.
6. The window can be closed with a button or Escape, and says when it cannot load.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and the window is checked in a browser at desktop and phone widths on a copy of the database.
