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

// Interface redesign (spec: docs/slices/ui_redesign_spec.md).
const ui = require("../supplier_graph/static/supplier_graph/demo.js");

test("ui 1. outstanding is never negative", () => {
  assert.strictEqual(ui.outstanding(500, 200), 300);
  assert.strictEqual(ui.outstanding(500, 700), 0);
});

test("ui 2. a line matches on status and search words", () => {
  const line = { status: "pending", search: "PO-1 BOLT-1 Hex Bolt Acme" };
  assert.ok(ui.matchesFilter(line, "all", ""));
  assert.ok(ui.matchesFilter(line, "pending", "  hex acme "));
  assert.ok(!ui.matchesFilter(line, "flagged", ""));
  assert.ok(!ui.matchesFilter(line, "all", "washer"));
});

test("ui 3. counts by status", () => {
  assert.deepStrictEqual(ui.countByStatus(["pending", "pending", "flagged"]), {
    all: 3, pending: 2, partial: 0, received: 0, flagged: 1,
  });
});

test("ui 4. delivery headline", () => {
  const data = { purchase_order: "PO-1", sku: "SKU-1", quantity_received: 200, quantity_ordered: 500, condition: "good" };
  assert.strictEqual(ui.deliveryHeadline({ data }), "PO-1 · SKU-1: 200 of 500 received (delivery: good)");
  assert.strictEqual(ui.deliveryHeadline({ data: {} }), "");
  assert.strictEqual(ui.deliveryHeadline(null), "");
});

test("ui 5. condition hints say whether units count", () => {
  assert.strictEqual(ui.conditionHint("good"), "Counts towards the order.");
  assert.strictEqual(ui.conditionHint("damaged"), "Does not count towards the order, and flags the line.");
  assert.strictEqual(ui.conditionHint("mismatched"), "Does not count towards the order, and flags the line.");
});

test("ui 2. every search word must match", () => {
  assert.ok(!ui.matchesFilter({ status: "pending", search: "Hex Bolt" }, "all", "hex washer"));
});

test("ui 4. no headline without a purchase order or a part number", () => {
  assert.strictEqual(ui.deliveryHeadline({ data: { sku: "SKU-1" } }), "");
  assert.strictEqual(ui.deliveryHeadline({ data: { purchase_order: "PO-1" } }), "");
});

// Per-supplier webhooks (spec: docs/slices/supplier_webhooks_spec.md).
test("supplier 6. a delivery says which supplier it went to", () => {
  assert.strictEqual(ui.recipient({ supplier_name: "Titan Alloys" }), "To Titan Alloys");
  assert.strictEqual(ui.recipient({ supplier_name: null }), "");
});

// Over-delivery (spec: docs/slices/over_delivery_spec.md).
test("over 2. warns only when good units would pass the order", () => {
  assert.strictEqual(
    ui.overDeliveryWarning(500, 0, 700, "good"),
    "This makes 700 received of 500 ordered, 200 over. Record it anyway?",
  );
  assert.strictEqual(ui.overDeliveryWarning(500, 300, 200, "good"), "");
  assert.strictEqual(
    ui.overDeliveryWarning(500, 500, 1, "good"),
    "This makes 501 received of 500 ordered, 1 over. Record it anyway?",
  );
  assert.strictEqual(ui.overDeliveryWarning(500, 0, 700, "damaged"), "");
  assert.strictEqual(ui.overDeliveryWarning(500, 700, 50, "damaged"), "");
  assert.strictEqual(ui.overDeliveryWarning(500, 700, 50, "mismatched"), "");
});

test("over 4. the line mark is empty unless the line is over", () => {
  assert.strictEqual(ui.overMark(500, 700), "200 over");
  assert.strictEqual(ui.overMark(500, 500), "");
  assert.strictEqual(ui.overMark(500, 200), "");
});

test("over 5. message and log line say how many are over", () => {
  const data = {
    receiving_event: { quantity: 700, condition: "good" },
    order_line: { quantity_received: 700, quantity_ordered: 500, status: "received" },
  };
  assert.strictEqual(
    describeResult(201, data, LABELS).text,
    "Recorded 700 received (good). Order line is now Received: 700 of 500 received, 200 over.",
  );
  const payload = {
    data: { purchase_order: "PO-1", sku: "SKU-1", quantity_received: 700, quantity_ordered: 500, quantity_over: 200, condition: "good" },
  };
  assert.strictEqual(ui.deliveryHeadline(payload), "PO-1 · SKU-1: 700 of 500 received, 200 over (delivery: good)");
});

// Webhook retries (spec: docs/slices/webhook_retries_spec.md).
test("retry 7. a failed webhook line says what, to whom, why and how often", () => {
  const item = {
    event_type: "order_line.partial",
    supplier_name: "Titan Alloys",
    error: "Could not reach the supplier's system.",
    attempts: 1,
    payload: { data: { purchase_order: "PO-1", sku: "SKU-1" } },
  };
  assert.strictEqual(
    ui.failureText(item),
    "PO-1 · SKU-1 to Titan Alloys (order_line.partial). Could not reach the supplier's system. Tried 1 time.",
  );
  assert.strictEqual(
    ui.failureText({ ...item, attempts: 0, error: "" }),
    "PO-1 · SKU-1 to Titan Alloys (order_line.partial). Not sent yet.",
  );
  assert.ok(ui.failureText({ ...item, attempts: 3 }).endsWith("Tried 3 times."));
});

// Automatic retries (spec: docs/slices/auto_retry_spec.md).
test("auto 9. a failed line says when it is next tried, or that it needs a person", () => {
  const item = {
    event_type: "order_line.partial",
    supplier_name: "Titan Alloys",
    error: "Could not reach the supplier's system.",
    attempts: 2,
    payload: { data: { purchase_order: "PO-1", sku: "SKU-1" } },
  };
  const at = "2026-01-10T12:02:00Z";
  assert.ok(
    ui.failureText({ ...item, state: "failed", next_attempt_at: at }).endsWith(
      `Tried 2 times. Next try due ${new Date(at).toLocaleTimeString()}.`,
    ),
  );
  assert.ok(ui.failureText({ ...item, state: "given_up" }).endsWith("Tried 2 times. Gave up: needs a person."));
  assert.ok(ui.failureText({ ...item, state: "sending" }).endsWith("Being sent now."));
});

// Who else supplies this (spec: docs/slices/other_suppliers_spec.md). Terms are the seed's.
const term = (supplier_name, lead_time_days, unit_price) => ({ supplier_name, lead_time_days, unit_price });

test("others 3. differences are worded against the current supplier", () => {
  const washer = term("Acme", 4, "0.06");
  const bolt = term("Acme", 5, "0.42");
  assert.deepStrictEqual(ui.compareTerms(term("Summit", 3, "0.05"), washer), {
    delivery: "1 day sooner",
    price: "$0.01 less each",
  });
  assert.deepStrictEqual(ui.compareTerms(term("Titan", 12, "0.38"), bolt), {
    delivery: "7 days later",
    price: "$0.04 less each",
  });
  assert.deepStrictEqual(ui.compareTerms(term("Precision", 18, "0.95"), bolt), {
    delivery: "13 days later",
    price: "$0.53 more each",
  });
  assert.deepStrictEqual(ui.compareTerms(bolt, bolt), { delivery: "Same delivery time", price: "Same price" });
});

test("others 4 and 5. sorting, with a missing price last", () => {
  const list = [
    term("Titan", 12, "0.38"),
    term("Unpriced", 1, null),
    term("Acme", 5, "0.42"),
    term("Zed", 5, "0.40"),
    term("Big", 30, "10.00"),
  ];
  const names = (by) => ui.sortSuppliers(list, by).map((s) => s.supplier_name);
  assert.deepStrictEqual(names("delivery"), ["Unpriced", "Zed", "Acme", "Titan", "Big"]);
  assert.strictEqual(list[0].supplier_name, "Titan", "the list given is not reordered");
  assert.deepStrictEqual(names("price"), ["Titan", "Zed", "Acme", "Big", "Unpriced"]);
  assert.strictEqual(list[0].supplier_name, "Titan", "the list given is not reordered");
  assert.strictEqual(ui.compareTerms(term("Unpriced", 1, null), term("Acme", 5, "0.42")).price, "");
  assert.strictEqual(ui.compareTerms(term("Acme", 5, "0.42"), term("Unpriced", 1, null)).price, "");
  assert.strictEqual(ui.priceText(null), "Price not on file");
  assert.strictEqual(ui.priceText("0.05"), "$0.05 each");
  assert.strictEqual(ui.priceText("0.5"), "$0.50 each");
});

// Login (spec: docs/slices/require_login_spec.md).
test("login 7. a refused submission says to sign in again", () => {
  const result = ui.describeResult(403, { detail: "x" }, {});
  assert.deepStrictEqual(result, {
    kind: "error",
    text: "You are signed out, so nothing was recorded. Reload the page, sign in and submit again.",
  });
});

test("history 5. totals by condition, leaving out empty ones", () => {
  const { deliveryTotals } = require("../supplier_graph/static/supplier_graph/demo.js");
  const deliveries = [
    { quantity: 300, condition: "good" },
    { quantity: 500, condition: "good" },
    { quantity: 200, condition: "damaged" },
  ];
  assert.strictEqual(deliveryTotals(deliveries), "Good: 800. Damaged: 200.");
  assert.strictEqual(deliveryTotals([{ quantity: 4, condition: "mismatched" }]), "Wrong item: 4.");
  assert.strictEqual(deliveryTotals([]), "");
});

test("history 2. who recorded a delivery", () => {
  const { recordedBy } = require("../supplier_graph/static/supplier_graph/demo.js");
  assert.strictEqual(recordedBy("clerk"), "Recorded by clerk");
  assert.strictEqual(recordedBy(null), "Recorded before sign-ins were required");
});

test("read API login 5. the suppliers window says when the sign-in has ended", () => {
  const { suppliersError } = require("../supplier_graph/static/supplier_graph/demo.js");
  assert.strictEqual(suppliersError(403), "You are signed out. Reload the page and sign in.");
  assert.strictEqual(
    suppliersError(500),
    "Could not load suppliers. Check the server is running, then close this and try again.",
  );
});


test("double submit 7. one id per delivery until the server answers", () => {
  const { submissionIds } = require("../supplier_graph/static/supplier_graph/demo.js");
  const ids = submissionIds();
  const first = ids.idFor("200 good");
  assert.match(first, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.strictEqual(ids.idFor("200 good"), first);
  const other = ids.idFor("100 good");
  assert.notStrictEqual(other, first);
  assert.strictEqual(ids.idFor("200 good"), first);
  ids.settle("200 good");
  assert.notStrictEqual(ids.idFor("200 good"), first);
  assert.strictEqual(ids.idFor("100 good"), other);
});

test("double submit 8. says a repeat was not counted again", () => {
  const data = {
    duplicate: true,
    receiving_event: { quantity: 200, condition: "good" },
    order_line: { quantity_received: 200, quantity_ordered: 500, status: "partial" },
  };
  assert.deepStrictEqual(describeResult(200, data, LABELS), {
    kind: "info",
    text: "This delivery was already recorded, so it was not counted again. Order line is Partially received: 200 of 500 received. If a second, separate delivery arrived, enter it again.",
  });
});

const desk = () => require("../supplier_graph/static/supplier_graph/demo.js");

test("correct 9. a repeat of a cancelled delivery says so", () => {
  const data = {
    duplicate: true,
    cancelled: true,
    order_line: { quantity_received: 0, quantity_ordered: 500, status: "pending" },
  };
  assert.deepStrictEqual(desk().describeResult(200, data, LABELS), {
    kind: "info",
    text: "This delivery was recorded and then cancelled, so it was not counted again. If it did arrive, enter it again.",
  });
});

test("correct 12. cancelled deliveries are left out of the totals", () => {
  const deliveries = [
    { condition: "good", quantity: 200, cancellation: null },
    { condition: "good", quantity: 300, cancellation: { reason: "x" } },
    { condition: "damaged", quantity: 5, cancellation: { reason: "x" } },
  ];
  assert.strictEqual(desk().deliveryTotals(deliveries), "Good: 200.");
});

test("correct 12. who cancelled, when and why", () => {
  const at = "2026-12-30T10:00:00Z";
  assert.strictEqual(
    desk().cancelledBy({ cancelled_by: "clerk", cancelled_at: at, reason: "Typed 300 for 30" }),
    `Cancelled by clerk, ${new Date(at).toLocaleString()}. Reason: Typed 300 for 30`,
  );
});

test("correct 12. says why a cancellation failed", () => {
  const { cancelError } = desk();
  assert.strictEqual(cancelError(409, { detail: "This delivery is already cancelled." }), "This delivery is already cancelled.");
  assert.strictEqual(cancelError(400, { reason: ["This field may not be blank."] }), "Say why you are cancelling it.");
  assert.strictEqual(cancelError(400, { reason: ["Ensure this field has no more than 500 characters."] }), "Ensure this field has no more than 500 characters.");
  assert.strictEqual(cancelError(403, null), "You are signed out. Reload the page and sign in.");
  assert.strictEqual(cancelError(500, null), "Could not cancel it. Close this window, open it again to see whether it was cancelled, then try again.");
});

test("correct 14. the log words a correction as one", () => {
  const data = {
    purchase_order: "PO-1001", sku: "A", quantity_ordered: 500, quantity_received: 200,
    quantity_over: 0, condition: "good", cancelled_quantity: 300,
  };
  assert.strictEqual(desk().deliveryHeadline({ data }), "PO-1001 · A: 200 of 500 received (cancelled a delivery of 300)");
});

test("restore 3. the record of each cancel and restore", () => {
  const at = "2026-12-30T10:00:00Z";
  const when = new Date(at).toLocaleString();
  assert.deepStrictEqual(
    desk().cancellationLines([
      { cancelled_by: "sam", cancelled_at: at, reason: "Duplicate?", restored_by: "jordan", restored_at: at },
      { cancelled_by: "sam", cancelled_at: at, reason: "Again", restored_by: null, restored_at: null },
    ]),
    [
      `Cancelled by sam, ${when}. Reason: Duplicate?`,
      `Restored by jordan, ${when}.`,
      `Cancelled by sam, ${when}. Reason: Again`,
    ],
  );
});

test("restore 8. says why a restore failed", () => {
  const { restoreError } = desk();
  const detail = "Only a supervisor can restore a cancelled delivery.";
  assert.strictEqual(restoreError(403, { detail }), detail);
  assert.strictEqual(restoreError(409, { detail: "This delivery is not cancelled." }), "This delivery is not cancelled.");
  assert.strictEqual(restoreError(403, { detail: "Authentication credentials were not provided." }), "You are signed out. Reload the page and sign in.");
  assert.strictEqual(restoreError(500, null), "Could not restore it. Close this window, open it again to see whether it was restored, then try again.");
});

test("restore 8. the log words a restore as one", () => {
  const data = {
    purchase_order: "PO-1001", sku: "A", quantity_ordered: 500, quantity_received: 500,
    quantity_over: 0, condition: "good", restored_quantity: 300,
  };
  assert.strictEqual(desk().deliveryHeadline({ data }), "PO-1001 · A: 500 of 500 received (restored a delivery of 300)");
});

test("own 6. a refusal to cancel is not reported as being signed out", () => {
  const { cancelError, whoCanCancel } = desk();
  const detail = "Only the person who recorded this delivery, or a supervisor, can cancel it.";
  assert.strictEqual(cancelError(403, { detail, code: "not_yours" }), detail);
  assert.strictEqual(cancelError(403, { detail: "CSRF Failed" }), "You are signed out. Reload the page and sign in.");
  assert.strictEqual(whoCanCancel("alex"), "Only alex or a supervisor can cancel this.");
  assert.strictEqual(whoCanCancel(null), "Only a supervisor can cancel this.");
});

test("warning 6. says who has not been told and what happens next", () => {
  const { warningText } = desk();
  assert.strictEqual(warningText({ given_up: 0, waiting: 0, suppliers: [], retrying: false }), "");
  assert.strictEqual(
    warningText({ given_up: 1, waiting: 1, suppliers: ["Acme"], retrying: true }),
    "Acme has not been told about 2 changes. 1 gave up and needs a person. 1 will be retried automatically.",
  );
  assert.strictEqual(
    warningText({ given_up: 0, waiting: 3, suppliers: ["Acme", "Titan"], retrying: false }),
    'Acme and Titan have not been told about 3 changes. Automatic retries are not running: run "python manage.py retry_webhooks --watch", or use Resend.',
  );
  assert.strictEqual(
    warningText({ given_up: 2, waiting: 0, suppliers: ["A", "B", "C"], retrying: false }),
    "A, B and C have not been told about 2 changes. 2 gave up and need a person.",
  );
  assert.strictEqual(
    warningText({ given_up: 1, waiting: 0, suppliers: ["Acme"], retrying: true }),
    "Acme has not been told about 1 change. 1 gave up and needs a person.",
  );
});
