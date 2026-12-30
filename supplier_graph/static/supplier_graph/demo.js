// Demo page script. The pure helpers are unit-tested with
// `node --test "frontend_tests/*.test.js"`; the DOM wiring below them only runs in a
// browser and is checked by hand. Webhook content is only ever written with
// textContent, never by parsing it as HTML, so a crafted payload cannot inject markup.

function describeResult(status, data, labels) {
  if (status === 200 && data && data.duplicate && data.cancelled) {
    return {
      kind: "info",
      text: "This delivery was recorded and then cancelled, so it was not counted again. If it did arrive, enter it again.",
    };
  }
  if (status === 200 && data && data.duplicate) {
    const line = data.order_line;
    const label = labels[line.status] ?? line.status;
    return {
      kind: "info",
      text: `This delivery was already recorded, so it was not counted again. Order line is ${label}: ${line.quantity_received} of ${line.quantity_ordered} received. If a second, separate delivery arrived, enter it again.`,
    };
  }
  if (status === 201 && data && data.receiving_event && data.order_line) {
    const ev = data.receiving_event;
    const line = data.order_line;
    const label = labels[line.status] ?? line.status;
    const mark = overMark(line.quantity_ordered, line.quantity_received);
    const over = mark ? `, ${mark}` : "";
    return {
      kind: "ok",
      text: `Recorded ${ev.quantity} received (${ev.condition}). Order line is now ${label}: ${line.quantity_received} of ${line.quantity_ordered} received${over}.`,
    };
  }
  if (status === 400 && data && typeof data === "object") {
    const parts = Object.entries(data).map(([field, messages]) => `${field}: ${[].concat(messages).join(" ")}`);
    return { kind: "error", text: `Could not record the event. ${parts.join(" ")}` };
  }
  // 403 means the sign-in has ended, or was replaced in another tab.
  if (status === 403) {
    return { kind: "error", text: "You are signed out, so nothing was recorded. Reload the page, sign in and submit again." };
  }
  return { kind: "error", text: `The server could not record the event (error ${status}). Try again.` };
}

function summariseDeliveries(deliveries, seenIds) {
  const entries = deliveries.map((delivery) => ({
    delivery,
    isNew: seenIds !== null && !seenIds.has(delivery.id),
  }));
  return { entries, newCount: entries.filter((e) => e.isNew).length };
}

function announcement(newDeliveries) {
  if (newDeliveries.length === 0) return "";
  if (newDeliveries.length > 1) return `${newDeliveries.length} new webhook deliveries.`;
  const d = newDeliveries[0];
  return `New webhook delivery: ${d.event_type}, ${d.signature_valid ? "signature OK" : "signature INVALID"}.`;
}

function outstanding(ordered, received) {
  return Math.max(ordered - received, 0);
}

function overMark(ordered, received) {
  return received > ordered ? `${received - ordered} over` : "";
}

// Only good units count towards the order (D-024), so only they can take a line over.
function overDeliveryWarning(ordered, received, quantity, condition) {
  const total = received + quantity;
  if (condition !== "good" || total <= ordered) return "";
  return `This makes ${total} received of ${ordered} ordered, ${overMark(ordered, total)}. Record it anyway?`;
}

function matchesFilter(line, status, query) {
  if (status !== "all" && line.status !== status) return false;
  const text = line.search.toLowerCase();
  return query.toLowerCase().split(/\s+/).every((word) => text.includes(word));
}

function countByStatus(statuses) {
  const counts = { all: statuses.length, pending: 0, partial: 0, received: 0, flagged: 0 };
  for (const status of statuses) counts[status] += 1;
  return counts;
}

function deliveryHeadline(payload) {
  const data = payload && payload.data;
  if (!data || !data.purchase_order || !data.sku) return "";
  const over = data.quantity_over ? `, ${data.quantity_over} over` : "";
  let what = `delivery: ${data.condition}`;
  if (data.cancelled_quantity) what = `cancelled a delivery of ${data.cancelled_quantity}`;
  if (data.restored_quantity) what = `restored a delivery of ${data.restored_quantity}`;
  return `${data.purchase_order} · ${data.sku}: ${data.quantity_received} of ${data.quantity_ordered} received${over} (${what})`;
}

function recipient(delivery) {
  return delivery.supplier_name ? `To ${delivery.supplier_name}` : "";
}

function conditionHint(condition) {
  return condition === "good" ? "Counts towards the order." : "Does not count towards the order, and flags the line.";
}

function failureText(item) {
  const data = item.payload.data;
  const what = `${data.purchase_order} · ${data.sku} to ${item.supplier_name} (${item.event_type}).`;
  if (item.state === "sending") return `${what} Being sent now.`;
  if (item.attempts === 0) return `${what} Not sent yet.`;
  const tried = `${what} ${item.error} Tried ${item.attempts} ${item.attempts === 1 ? "time" : "times"}.`;
  if (item.state === "given_up") return `${tried} Gave up: needs a person.`;
  if (!item.next_attempt_at) return tried;
  return `${tried} Next try due ${new Date(item.next_attempt_at).toLocaleTimeString()}.`;
}

// Prices arrive as exact decimal text; compare them in whole cents, never as fractions.
function priceCents(text) {
  if (text === null || text === undefined) return null;
  const [units, cents = ""] = String(text).split(".");
  return Number(units) * 100 + Number(cents.padEnd(2, "0"));
}

function money(cents) {
  return `$${Math.floor(cents / 100)}.${String(cents % 100).padStart(2, "0")}`;
}

function priceText(text) {
  const cents = priceCents(text);
  return cents === null ? "Price not on file" : `${money(cents)} each`;
}

function days(count) {
  return `${count} ${count === 1 ? "day" : "days"}`;
}

// How another supplier's terms differ from those of the one on the order (D-052).
function compareTerms(other, current) {
  const wait = other.lead_time_days - current.lead_time_days;
  const delivery = wait === 0 ? "Same delivery time" : `${days(Math.abs(wait))} ${wait < 0 ? "sooner" : "later"}`;
  const theirs = priceCents(other.unit_price);
  const ours = priceCents(current.unit_price);
  if (theirs === null || ours === null) return { delivery, price: "" };
  const gap = theirs - ours;
  const price = gap === 0 ? "Same price" : `${money(Math.abs(gap))} ${gap < 0 ? "less" : "more"} each`;
  return { delivery, price };
}

function sortSuppliers(suppliers, by) {
  const cost = (s) => priceCents(s.unit_price) ?? Number.MAX_SAFE_INTEGER;
  const byDelivery = (a, b) => a.lead_time_days - b.lead_time_days;
  const byPrice = (a, b) => cost(a) - cost(b);
  const [first, second] = by === "price" ? [byPrice, byDelivery] : [byDelivery, byPrice];
  return [...suppliers].sort((a, b) => first(a, b) || second(a, b) || a.supplier_name.localeCompare(b.supplier_name));
}

const CONDITION_NAMES = { good: "Good", damaged: "Damaged", mismatched: "Wrong item" };

// Units by condition, so good units are not confused with everything that arrived (D-060).
function deliveryTotals(deliveries) {
  const standing = deliveries.filter((d) => !d.cancellation);
  return Object.entries(CONDITION_NAMES)
    .map(([condition, name]) => {
      const units = standing.filter((d) => d.condition === condition).reduce((sum, d) => sum + d.quantity, 0);
      return units ? `${name}: ${units}.` : "";
    })
    .filter(Boolean)
    .join(" ");
}

function recordedBy(username) {
  return username ? `Recorded by ${username}` : "Recorded before sign-ins were required";
}

function cancelledBy({ cancelled_by, cancelled_at, reason }) {
  return `Cancelled by ${cancelled_by}, ${new Date(cancelled_at).toLocaleString()}. Reason: ${reason}`;
}

function cancelError(status, data) {
  if (status === 403 && data?.code === "not_yours") return data.detail;
  if (status === 403) return "You are signed out. Reload the page and sign in.";
  if (status === 409 && data?.detail) return data.detail;
  const reason = data?.reason ? [].concat(data.reason).join(" ") : "";
  if (status === 400 && reason) return /blank|required/.test(reason) ? "Say why you are cancelling it." : reason;
  return "Could not cancel it. Close this window, open it again to see whether it was cancelled, then try again.";
}

// The whole record of one delivery, in the order it happened (D-079).
function cancellationLines(cancellations) {
  return cancellations.flatMap((c) =>
    c.restored_at ? [cancelledBy(c), `Restored by ${c.restored_by}, ${new Date(c.restored_at).toLocaleString()}.`] : [cancelledBy(c)],
  );
}

function restoreError(status, data) {
  const detail = data?.detail ?? "";
  if (status === 409 && detail) return detail;
  if (status === 403) return detail.startsWith("Only a supervisor") ? detail : "You are signed out. Reload the page and sign in.";
  return "Could not restore it. Close this window, open it again to see whether it was restored, then try again.";
}

function whoCanCancel(recorder) {
  return `Only ${recorder ? `${recorder} or ` : ""}a supervisor can cancel this.`;
}

// What suppliers have not been told, and whether anything is still trying (D-090).
function warningText({ given_up, waiting, suppliers, retrying }) {
  const total = given_up + waiting;
  if (total === 0) return "";
  const names = suppliers.length > 1 ? `${suppliers.slice(0, -1).join(", ")} and ${suppliers.at(-1)}` : suppliers[0];
  const parts = [`${names} ${suppliers.length > 1 ? "have" : "has"} not been told about ${total} ${total === 1 ? "change" : "changes"}.`];
  if (given_up) parts.push(`${given_up} gave up and ${given_up === 1 ? "needs" : "need"} a person.`);
  if (waiting) {
    parts.push(retrying ? `${waiting} will be retried automatically.` : 'Automatic retries are not running: run "python manage.py retry_webhooks --watch", or use Resend.');
  }
  return parts.join(" ");
}

function suppliersError(status) {
  if (status === 403) return "You are signed out. Reload the page and sign in.";
  return "Could not load suppliers. Check the server is running, then close this and try again.";
}

const NO_ANSWER =
  "No answer from the server, so this may or may not have been recorded. Submit the same details again without reloading the page: it will not be counted twice.";

// A version 4 UUID. crypto.randomUUID is missing on plain http away from localhost.
function newSubmissionId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

// The same details keep the same id until the server has answered for them (D-068).
function submissionIds() {
  const unanswered = new Map();
  return {
    idFor(details) {
      if (!unanswered.has(details)) unanswered.set(details, newSubmissionId());
      return unanswered.get(details);
    },
    settle(details) {
      unanswered.delete(details);
    },
  };
}

if (typeof module !== "undefined") {
  module.exports = {
    describeResult,
    summariseDeliveries,
    announcement,
    outstanding,
    matchesFilter,
    countByStatus,
    deliveryHeadline,
    conditionHint,
    recipient,
    overMark,
    overDeliveryWarning,
    failureText,
    priceText,
    compareTerms,
    sortSuppliers,
    suppliersError,
    deliveryTotals,
    recordedBy,
    cancelledBy,
    cancelError,
    whoCanCancel,
    warningText,
    cancellationLines,
    restoreError,
    submissionIds,
  };
}

if (typeof document !== "undefined") {
  const STATUS_LABELS = JSON.parse(document.getElementById("status-labels").textContent);
  const form = document.getElementById("receive-form");
  const submitButton = document.getElementById("submit-button");
  const messageEl = document.getElementById("message");
  const logEl = document.getElementById("log");
  const announcerEl = document.getElementById("announcer");
  let seenIds = null;
  // How many log refreshes (2 s apart) a delivery keeps its "new" marker, so it is long enough to notice.
  const NEW_MARKER_POLLS = 3;
  const newMarkers = new Map();

  // Django's proof that a POST came from this page; it is in the sign-out form.
  const csrfToken = () => document.querySelector('[name="csrfmiddlewaretoken"]').value;

  function element(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function showMessage(kind, text, rawStatus, rawData) {
    messageEl.replaceChildren();
    messageEl.className = "message msg-" + kind;
    messageEl.setAttribute("role", kind === "error" ? "alert" : "status");
    messageEl.append(document.createTextNode(text));
    if (rawData !== undefined) {
      const details = element("details");
      details.append(element("summary", "", "Raw response"));
      details.append(element("pre", "raw", rawStatus + "\n" + JSON.stringify(rawData, null, 2)));
      messageEl.append(details);
    }
    // The panel or the page may have to scroll, or the answer lands off screen.
    messageEl.scrollIntoView({ block: "nearest" });
  }

  const rows = [...document.querySelectorAll("#order-lines tbody tr")];
  const tiles = [...document.querySelectorAll(".tile")];
  const searchEl = document.getElementById("line-search");
  const noMatchesEl = document.getElementById("no-matches");
  const summaryEl = document.getElementById("line-summary");
  const hintEl = document.getElementById("condition-hint");
  let activeFilter = "all";

  const selectedRow = () => rows.find((row) => row.dataset.orderLineId === form.order_line.value);

  const overDialog = document.getElementById("over-dialog");

  // Resolves to true only if "Record it" is chosen; Cancel and Escape both decline.
  function confirmOver(text) {
    document.getElementById("over-text").textContent = text;
    overDialog.returnValue = "";
    overDialog.showModal();
    return new Promise((resolve) => {
      overDialog.addEventListener("close", () => resolve(overDialog.returnValue === "record"), { once: true });
    });
  }

  function applyFilter() {
    let shown = 0;
    for (const row of rows) {
      const line = { status: row.dataset.status, search: row.dataset.search };
      row.hidden = !matchesFilter(line, activeFilter, searchEl.value.trim());
      if (!row.hidden) shown += 1;
    }
    noMatchesEl.hidden = shown > 0 || rows.length === 0;
    for (const tile of tiles) tile.setAttribute("aria-pressed", String(tile.dataset.filter === activeFilter));
  }

  function updateCounts() {
    const counts = countByStatus(rows.map((row) => row.dataset.status));
    for (const tile of tiles) tile.querySelector("strong").textContent = counts[tile.dataset.filter];
  }

  // Shows what is left on the chosen line and fills that quantity in.
  function selectLine() {
    const row = selectedRow();
    for (const other of rows) other.classList.toggle("is-selected", other === row);
    if (!row) return;
    const left = outstanding(Number(row.dataset.ordered), Number(row.dataset.received));
    summaryEl.textContent = left > 0 ? `${left} of ${row.dataset.ordered} still to receive.` : "Nothing outstanding on this line.";
    form.quantity.value = left > 0 ? left : 1;
  }

  function updateRow(row, line) {
    row.dataset.status = line.status;
    row.dataset.received = line.quantity_received;
    row.querySelector(".qty-received").textContent = line.quantity_received;
    row.querySelector("progress").value = line.quantity_received;
    const mark = row.querySelector(".over-mark");
    mark.textContent = overMark(line.quantity_ordered, line.quantity_received);
    mark.hidden = mark.textContent === "";
    const badge = row.querySelector(".line-status");
    badge.textContent = STATUS_LABELS[line.status] ?? line.status;
    badge.className = "badge line-status status-" + line.status;
    const option = [...form.order_line.options].find((o) => o.value === row.dataset.orderLineId);
    option.textContent = `${row.dataset.po} / ${row.dataset.sku} (${line.quantity_received}/${line.quantity_ordered})`;
  }

  const suppliersDialog = document.getElementById("suppliers-dialog");
  const suppliersState = document.getElementById("suppliers-state");
  const suppliersBody = document.getElementById("suppliers-body");
  let shownSuppliers = { current: null, others: [] };
  // Stops a slow answer for one line filling the window opened for another.
  let supplierRequest = 0;

  function supplierCard(supplier, current) {
    const card = element(current ? "li" : "div", "supplier-card");
    card.append(element("p", "supplier-name", supplier.supplier_name));
    const difference = current ? compareTerms(supplier, current) : null;
    const facts = element("dl");
    for (const [label, value, note] of [
      ["Delivery", `Usually ${days(supplier.lead_time_days)}`, difference?.delivery],
      ["Price", priceText(supplier.unit_price), difference?.price],
      ["Certification", supplier.certification_level_display],
    ]) {
      const cell = element("dd", "", value);
      if (note) {
        const better = /sooner|less/.test(note) ? "better" : /later|more/.test(note) ? "worse" : "same";
        cell.append(element("span", "difference difference-" + better, note));
      }
      facts.append(element("dt", "", label), cell);
    }
    card.append(facts);
    if (supplier.contact_email) {
      const link = element("a", "", supplier.contact_email);
      link.href = "mailto:" + supplier.contact_email;
      const contact = element("p", "supplier-contact", "Contact: ");
      contact.append(link);
      card.append(contact);
    }
    return card;
  }

  function renderSuppliers() {
    const by = suppliersDialog.querySelector('input[name="sort"]:checked').value;
    const { current, others } = shownSuppliers;
    document.getElementById("supplier-list").replaceChildren(
      ...sortSuppliers(others, by).map((s) => supplierCard(s, current)),
    );
  }

  async function showSuppliers(row) {
    const request = ++supplierRequest;
    document.getElementById("suppliers-title").textContent = `Who else supplies ${row.dataset.partName}?`;
    suppliersBody.hidden = true;
    suppliersState.textContent = "Loading…";
    suppliersDialog.querySelector('input[value="delivery"]').checked = true;
    suppliersDialog.showModal();
    try {
      const res = await fetch(`/api/parts/${encodeURIComponent(row.dataset.sku)}/suppliers/`);
      if (!res.ok) throw Object.assign(new Error(res.status), { status: res.status });
      const { suppliers } = await res.json();
      if (request !== supplierRequest) return;
      const current = suppliers.find((s) => String(s.supplier_id) === row.dataset.supplierId);
      shownSuppliers = { current, others: suppliers.filter((s) => s !== current) };
      document.getElementById("current-supplier").replaceChildren(supplierCard(current));
      renderSuppliers();
      suppliersState.textContent = "";
      suppliersBody.hidden = false;
    } catch (err) {
      if (request === supplierRequest) {
        suppliersState.textContent = suppliersError(err.status);
      }
    }
  }

  suppliersDialog.addEventListener("change", renderSuppliers);
  for (const row of rows) {
    row.querySelector(".others")?.addEventListener("click", () => showSuppliers(row));
  }

  const historyDialog = document.getElementById("history-dialog");
  const historyState = document.getElementById("history-state");
  const historyTotals = document.getElementById("history-totals");
  const historyList = document.getElementById("history-list");
  // As for suppliers: a slow answer must not fill the window opened for another line.
  let historyRequest = 0;

  function setDeliveryCount(row, count) {
    row.dataset.deliveries = count;
    const button = row.querySelector(".history");
    button.textContent = `Delivery history (${count})`;
    button.setAttribute("aria-label", `Delivery history of ${row.dataset.po} ${row.dataset.sku}: ${count}`);
    button.hidden = count === 0;
    row.querySelector(".no-history").hidden = count > 0;
  }

  function showProblem(problem, text) {
    problem.textContent = text;
    problem.scrollIntoView({ block: "nearest" });
  }

  async function cancelDelivery(row, delivery, reason, button, problem) {
    const request = historyRequest;
    button.disabled = true;
    problem.textContent = "";
    let res = null;
    let data = null;
    try {
      res = await fetch(`/api/receiving-events/${delivery.id}/cancel/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
        body: JSON.stringify({ reason }),
      });
      data = await res.json();
    } catch (err) {
      data = null;
    }
    button.disabled = false;
    if (!res?.ok || data === null) {
      showProblem(problem, cancelError(res?.status, data));
      return;
    }
    await changeApplied(row, data, request, "Delivery cancelled.");
  }

  // Shows the figures after a cancel or restore, on the desk and in the window.
  async function changeApplied(row, data, request, message) {
    updateRow(row, data.order_line);
    updateOrderStatus(data.purchase_order);
    updateCounts();
    applyFilter();
    selectLine();
    refreshLog();
    // The window may have been closed, or opened for another line, while this was in flight.
    if (!historyDialog.open || request !== historyRequest) return;
    await showHistory(row);
    historyState.textContent = message;
    historyState.focus();
  }

  async function restoreDelivery(row, delivery, button, problem) {
    const request = historyRequest;
    button.disabled = true;
    problem.textContent = "";
    let res = null;
    let data = null;
    try {
      res = await fetch(`/api/receiving-events/${delivery.id}/restore/`, {
        method: "POST",
        headers: { "X-CSRFToken": csrfToken() },
      });
      data = await res.json();
    } catch (err) {
      data = null;
    }
    button.disabled = false;
    if (!res?.ok || data === null) {
      showProblem(problem, restoreError(res?.status, data));
      return;
    }
    await changeApplied(row, data, request, "Delivery restored.");
  }

  function restoreControls(row, delivery) {
    const box = element("div", "cancel");
    const button = element("button", "restore", "Restore this delivery");
    button.type = "button";
    const problem = element("p", "cancel-problem");
    problem.setAttribute("role", "alert");
    button.addEventListener("click", () => restoreDelivery(row, delivery, button, problem));
    box.append(button, problem);
    return box;
  }

  function cancelControls(row, delivery) {
    const box = element("div", "cancel");
    const open = element("button", "cancel-open", "Cancel this delivery");
    open.type = "button";
    const form = element("form", "cancel-form");
    form.hidden = true;
    const label = element("label", "", "Reason (kept here, not sent to the supplier)");
    const input = element("input");
    input.required = true;
    input.maxLength = 500;
    label.append(input);
    const confirm = element("button", "cancel-confirm", "Cancel delivery");
    const keep = element("button", "cancel-keep", "Keep it");
    keep.type = "button";
    const problem = element("p", "cancel-problem");
    problem.setAttribute("role", "alert");
    form.append(label, confirm, keep, problem);
    const show = (asking) => {
      form.hidden = !asking;
      open.hidden = asking;
      (asking ? input : open).focus();
    };
    open.addEventListener("click", () => show(true));
    keep.addEventListener("click", () => show(false));
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      cancelDelivery(row, delivery, input.value, confirm, problem);
    });
    box.append(open, form);
    return box;
  }

  function deliveryEntry(row, delivery, canRestore) {
    const li = element("li", delivery.cancellation ? "delivery is-cancelled" : "delivery");
    const head = element("p", "delivery-head");
    head.append(element("strong", "", `${delivery.quantity} ${delivery.quantity === 1 ? "unit" : "units"}`));
    head.append(element("span", "badge condition-" + delivery.condition, CONDITION_NAMES[delivery.condition]));
    if (delivery.cancellation) head.append(element("span", "badge badge-cancelled", "Cancelled"));
    li.append(head);
    li.append(element("p", "delivery-meta", `${new Date(delivery.received_at).toLocaleString()} · ${recordedBy(delivery.received_by)}`));
    if (delivery.supplier_note) li.append(element("p", "delivery-note", `Note to supplier: ${delivery.supplier_note}`));
    for (const line of cancellationLines(delivery.cancellations)) li.append(element("p", "delivery-note", line));
    if (!delivery.cancellation) {
      li.append(delivery.can_cancel ? cancelControls(row, delivery) : element("p", "delivery-meta", whoCanCancel(delivery.received_by)));
    } else if (canRestore) li.append(restoreControls(row, delivery));
    return li;
  }

  async function showHistory(row) {
    const request = ++historyRequest;
    document.getElementById("history-title").textContent = `Delivery history: ${row.dataset.partName}`;
    document.getElementById("history-line").textContent =
      `${row.dataset.po} · ${row.dataset.sku} · ${row.dataset.supplier} · ${row.dataset.received} of ${row.dataset.ordered} received`;
    historyTotals.textContent = "";
    historyList.replaceChildren();
    historyState.textContent = "Loading…";
    historyDialog.showModal();
    try {
      const res = await fetch(`/api/demo/order-lines/${row.dataset.orderLineId}/deliveries/`);
      if (!res.ok) throw new Error(res.status);
      const { deliveries, can_restore } = await res.json();
      if (request !== historyRequest) return;
      historyTotals.textContent = deliveryTotals(deliveries);
      historyList.replaceChildren(...deliveries.map((delivery) => deliveryEntry(row, delivery, can_restore)));
      historyState.textContent = deliveries.length ? "" : "No deliveries yet.";
    } catch (err) {
      if (request !== historyRequest) return;
      historyState.textContent = err.message === "403"
        ? "You are signed out. Reload the page and sign in."
        : "Could not load the delivery history. Check the server is running, then close this and try again.";
    }
  }

  for (const row of rows) {
    row.querySelector(".history").addEventListener("click", () => showHistory(row));
  }

  // One order can have several lines on the desk; they all show its status.
  function updateOrderStatus(order) {
    for (const other of rows) {
      if (other.dataset.po === order.po_number) other.querySelector(".order-status").textContent = order.status_display;
    }
  }

  for (const tile of tiles) {
    tile.addEventListener("click", () => {
      activeFilter = tile.dataset.filter;
      applyFilter();
    });
  }
  searchEl.addEventListener("input", applyFilter);
  form.order_line.addEventListener("change", selectLine);
  form.addEventListener("change", (e) => {
    if (e.target.name === "condition") hintEl.textContent = conditionHint(e.target.value);
  });
  for (const row of rows) {
    row.querySelector(".receive").addEventListener("click", () => {
      form.order_line.value = row.dataset.orderLineId;
      selectLine();
      form.quantity.focus({ preventScroll: true });
      form.quantity.select();
      form.closest("section").scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }
  // Start on the first line that still needs something.
  const firstOpen = rows.find((row) => row.dataset.status !== "received");
  if (firstOpen) form.order_line.value = firstOpen.dataset.orderLineId;
  selectLine();

  const ids = submissionIds();

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = {
      order_line: Number(form.order_line.value),
      quantity: Number(form.quantity.value),
      condition: form.condition.value,
      supplier_note: form.supplier_note.value,
    };

    const chosen = selectedRow();
    const warning = chosen
      ? overDeliveryWarning(Number(chosen.dataset.ordered), Number(chosen.dataset.received), body.quantity, body.condition)
      : "";
    if (warning && !(await confirmOver(warning))) {
      showMessage("info", "Not recorded. Check the quantity and submit again.");
      return;
    }

    const details = JSON.stringify(body);
    body.submission_id = ids.idFor(details);
    submitButton.disabled = true;
    showMessage("info", "Submitting…");
    document.getElementById("failed-status").textContent = "";

    try {
      const res = await fetch("/api/receiving-events/", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
        body: JSON.stringify(body),
      });
      let data = null;
      try {
        data = await res.json();
      } catch (err) {
        data = null;
      }
      const result = describeResult(res.status, data, STATUS_LABELS);
      // A success whose body was cut off is no answer either.
      if (res.ok && data === null) showMessage("error", NO_ANSWER);
      else showMessage(result.kind, result.text, res.status, data === null ? undefined : data);
      // Recorded or refused: the next submission of these details is a new delivery.
      if ((res.ok && data !== null) || res.status === 400) ids.settle(details);

      if (res.ok && data !== null) {
        const row = rows.find((r) => r.dataset.orderLineId === String(body.order_line));
        if (row) {
          updateRow(row, data.order_line);
          setDeliveryCount(row, Number(row.dataset.deliveries) + 1);
          updateOrderStatus(data.purchase_order);
          updateCounts();
          applyFilter();
          form.supplier_note.value = "";
          selectLine();
        }
      }
    } catch (err) {
      showMessage("error", NO_ANSWER);
    } finally {
      submitButton.disabled = false;
    }

    refreshLog();
  });

  let renderedKey = "";

  function renderLog(deliveries) {
    if (deliveries.length === 0) {
      renderedKey = "";
      logEl.replaceChildren(
        element("li", "empty", 'No deliveries yet. Run "python manage.py seed_demo_data" if the suppliers have no webhook URL.'),
      );
      return;
    }
    const { entries, newCount } = summariseDeliveries(deliveries, seenIds);
    for (const [id, polls] of newMarkers) {
      if (polls <= 1) newMarkers.delete(id);
      else newMarkers.set(id, polls - 1);
    }
    for (const e of entries) if (e.isNew) newMarkers.set(e.delivery.id, NEW_MARKER_POLLS);
    // Rebuild only when something changed, so an opened payload and keyboard focus stay put.
    const key = entries.map(({ delivery }) => `${delivery.id}:${newMarkers.has(delivery.id)}`).join();
    if (key === renderedKey) return;
    renderedKey = key;
    const openIds = new Set([...logEl.querySelectorAll("details[open]")].map((d) => d.dataset.id));
    const focusedId = logEl.contains(document.activeElement) ? document.activeElement.parentElement.dataset.id : null;
    logEl.replaceChildren(
      ...entries.map(({ delivery }) => {
        const isNew = newMarkers.has(delivery.id);
        const li = element("li", "log-entry" + (isNew ? " is-new" : ""));
        const head = element("div", "log-head");
        if (isNew) head.append(element("span", "new-tag", "new"));
        head.append(element("span", "log-type", delivery.event_type));
        head.append(
          element(
            "span",
            "badge " + (delivery.signature_valid ? "badge-ok" : "badge-bad"),
            delivery.signature_valid ? "signature OK" : "SIGNATURE INVALID",
          ),
        );
        head.append(element("span", "log-time", new Date(delivery.received_at).toLocaleString()));
        li.append(head);
        const to = recipient(delivery);
        if (to) li.append(element("p", "log-headline", to));
        const headline = deliveryHeadline(delivery.payload);
        if (headline) li.append(element("p", "log-headline", headline));
        const note = delivery.payload?.data?.supplier_note;
        if (note) li.append(element("p", "log-note", `Note to supplier: ${note}`));
        const details = element("details");
        details.dataset.id = delivery.id;
        details.open = openIds.has(String(delivery.id));
        details.append(element("summary", "", "Payload"));
        details.append(element("pre", "raw", JSON.stringify(delivery.payload, null, 2)));
        li.append(details);
        return li;
      }),
    );
    if (focusedId) logEl.querySelector(`details[data-id="${focusedId}"] summary`)?.focus();
    if (newCount > 0) {
      announcerEl.textContent = announcement(entries.filter((e) => e.isNew).map((e) => e.delivery));
    }
  }

  async function refreshLog() {
    try {
      const res = await fetch("/api/demo/webhook-log/");
      if (res.status === 403) {
        renderedKey = "";
        logEl.replaceChildren(element("li", "empty", "You are signed out. Reload the page and sign in."));
        return;
      }
      const deliveries = await res.json();
      renderLog(deliveries);
      seenIds = new Set(deliveries.map((d) => d.id));
    } catch (err) {
      renderedKey = "";
      logEl.replaceChildren(element("li", "empty", "Could not load the webhook log. It will retry in 2 seconds."));
    }
  }

  const failedEl = document.getElementById("failed");
  const failedList = document.getElementById("failed-list");
  const failedStatus = document.getElementById("failed-status");
  let failedKey = "";

  async function resend(id, button) {
    button.disabled = true;
    try {
      const res = await fetch(`/api/demo/failed-webhooks/${id}/resend/`, { method: "POST", headers: { "X-CSRFToken": csrfToken() } });
      if (!res.ok) throw new Error(res.status);
      const result = await res.json();
      failedStatus.textContent = result.delivered ? "Delivered." : result.busy ? result.error : `Still not delivered. ${result.error}`;
    } catch (err) {
      failedStatus.textContent = err.message === "403"
        ? "You are signed out. Reload the page and sign in."
        : "Could not resend. Check that the server is running, then try again.";
    }
    button.disabled = false;
    await refreshFailed();
    // Disabling the button dropped focus; put it back, or on the result if the row has gone.
    (failedList.querySelector(`button[data-id="${id}"]`) ?? failedStatus).focus();
    refreshLog();
  }

  async function refreshFailed() {
    let items;
    try {
      const res = await fetch("/api/demo/failed-webhooks/");
      if (!res.ok) return; // The log below says why.
      items = await res.json();
    } catch (err) {
      return; // The log below already says when the server cannot be reached.
    }
    failedEl.hidden = items.length === 0;
    const key = items.map((item) => `${item.id}:${item.attempts}:${item.state}`).join();
    if (key === failedKey) return;
    failedKey = key;
    const focusedId = failedList.contains(document.activeElement) ? document.activeElement.dataset.id : null;
    failedList.replaceChildren(
      ...items.map((item) => {
        const li = element("li");
        const button = element("button", "resend", "Resend");
        button.type = "button";
        button.dataset.id = item.id;
        button.setAttribute("aria-label", `Resend ${failureText(item)}`);
        button.addEventListener("click", () => resend(item.id, button));
        li.append(element("span", "", failureText(item)), button);
        return li;
      }),
    );
    if (focusedId) failedList.querySelector(`button[data-id="${focusedId}"]`)?.focus();
  }

  const warningEl = document.getElementById("delivery-warning");
  const warningTextEl = document.getElementById("delivery-warning-text");

  async function refreshWarning() {
    let text;
    try {
      const res = await fetch("/api/demo/delivery-warning/");
      if (!res.ok) return; // The log below says why.
      text = warningText(await res.json());
    } catch (err) {
      return;
    }
    // Written only when it changes, so it is announced once.
    if (warningTextEl.textContent !== text) warningTextEl.textContent = text;
    warningEl.hidden = text === "";
  }

  refreshLog();
  refreshFailed();
  refreshWarning();
  setInterval(refreshWarning, 2000);
  setInterval(refreshLog, 2000);
  setInterval(refreshFailed, 2000);
}
