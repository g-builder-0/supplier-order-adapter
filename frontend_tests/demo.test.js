// Tests for the pure helpers in demo.js (spec: docs/slices/frontend_polish_spec.md).
// Run with: node --test "frontend_tests/*.test.js"
const test = require("node:test");
const assert = require("node:assert");
const { describeResult, summariseDeliveries, announcement } = require("../supplier_graph/static/supplier_graph/demo.js");

const LABELS = { partial: "Partially received", received: "Received" };

test("7. success message for a 201", () => {
  const data = {
    receiving_event: { quantity: 200, condition: "good" },
    order_line: { quantity_received: 200, quantity_ordered: 500, status: "partial" },
  };
  assert.deepStrictEqual(describeResult(201, data, LABELS), {
    kind: "ok",
    text: "Recorded 200 received (good). Order line is now Partially received: 200 of 500 received.",
  });
});

test("8. validation message for a 400, one field", () => {
  const data = { quantity: ["quantity must be greater than zero."] };
  assert.deepStrictEqual(describeResult(400, data, LABELS), {
    kind: "error",
    text: "Could not record the event. quantity: quantity must be greater than zero.",
  });
});

test("8. validation message for a 400, several fields in the order given", () => {
  const data = { order_line: ["Pick an order line."], quantity: ["Enter a whole number."] };
  assert.strictEqual(
    describeResult(400, data, LABELS).text,
    "Could not record the event. order_line: Pick an order line. quantity: Enter a whole number.",
  );
});

test("9. generic message for other failures", () => {
  assert.deepStrictEqual(describeResult(500, null, LABELS), {
    kind: "error",
    text: "The server could not record the event (error 500). Try again.",
  });
});

const d = (id, type = "order_line.partial", valid = true) => ({ id, event_type: type, signature_valid: valid });

test("10. only unseen deliveries are new", () => {
  const result = summariseDeliveries([d(3), d(2), d(1)], new Set([1, 2]));
  assert.deepStrictEqual(result.entries.map((e) => [e.delivery.id, e.isNew]), [[3, true], [2, false], [1, false]]);
  assert.strictEqual(result.newCount, 1);
});

test("10. nothing is new on first load", () => {
  const result = summariseDeliveries([d(2), d(1)], null);
  assert.strictEqual(result.newCount, 0);
  assert.ok(result.entries.every((e) => e.isNew === false));
});

test("11. announcement wording", () => {
  assert.strictEqual(announcement([d(3)]), "New webhook delivery: order_line.partial, signature OK.");
  assert.strictEqual(announcement([d(3), d(4)]), "2 new webhook deliveries.");
  assert.strictEqual(
    announcement([d(3, "order_line.received", false)]),
    "New webhook delivery: order_line.received, signature INVALID.",
  );
  assert.strictEqual(announcement([]), "");
});
