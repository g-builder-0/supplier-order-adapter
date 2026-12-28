# Slice: a webhook destination and secret for each supplier

Status: Done

## Goal
An event about one supplier's order goes only to that supplier, signed with a secret only that supplier holds. The supplier endpoints here are simulated: they are all this app, standing in for systems that do not exist.

## In scope
- A webhook URL on each supplier; a signing secret for each supplier.
- A stand-in receiver per supplier, and the supplier's name in the log.
- The seed command points each seeded supplier at its stand-in receiver.

## Out of scope
- Retries, or a record of failed sends.
- Suppliers registering their own URL.
- Changing one supplier's secret without changing the others.

## Worked examples
- An order from supplier A: the event goes to A's URL, signed with A's secret, and nothing goes to supplier B.
- A supplier with no URL: nothing is sent, and the delivery is still recorded.
- A supplier's secret is HMAC-SHA256 of the text `supplier:<id>` using `WEBHOOK_SECRET` as the key.

## Cases
1. The event goes to the order's supplier's URL, signed with that supplier's secret.
2. With no URL nothing is sent, and the receiving event is still recorded.
3. A supplier's secret follows the formula above, and two suppliers' secrets differ.
4. A supplier's receiver accepts its own signature, rejects another supplier's, and records which supplier it is.
5. An unknown supplier's receiver returns 404 and records nothing.
6. The log endpoint gives the supplier's name, and the page shows it as "To <name>".
7. Seeding gives each seeded supplier its own receiver URL and does not overwrite a URL already set.

## Definition of done
The four definition-of-done commands in `CLAUDE.md` pass, and deliveries to two suppliers are tried on a running server.
