// Demo page script. The three pure helpers are unit-tested with
// `node --test "frontend_tests/*.test.js"`; the DOM wiring below them only runs in a
// browser and is checked by hand. Webhook content is only ever written with
// textContent, never by parsing it as HTML, so a crafted payload cannot inject markup.

function describeResult(status, data, labels) {
  if (status === 201 && data && data.receiving_event && data.order_line) {
    const ev = data.receiving_event;
    const line = data.order_line;
    const label = labels[line.status] ?? line.status;
    return {
      kind: "ok",
      text: `Recorded ${ev.quantity} received (${ev.condition}). Order line is now ${label}: ${line.quantity_received} of ${line.quantity_ordered} received.`,
    };
  }
  if (status === 400 && data && typeof data === "object") {
    const parts = Object.entries(data).map(([field, messages]) => `${field}: ${[].concat(messages).join(" ")}`);
    return { kind: "error", text: `Could not record the event. ${parts.join(" ")}` };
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

if (typeof module !== "undefined") {
  module.exports = { describeResult, summariseDeliveries, announcement };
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
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = {
      order_line: Number(form.order_line.value),
      quantity: Number(form.quantity.value),
      condition: form.condition.value,
      supplier_note: form.supplier_note.value,
    };

    submitButton.disabled = true;
    showMessage("info", "Submitting…");

    try {
      const res = await fetch("/api/receiving-events/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      let data = null;
      try {
        data = await res.json();
      } catch (err) {
        data = null;
      }
      const result = describeResult(res.status, data, STATUS_LABELS);
      showMessage(result.kind, result.text, res.status, data === null ? undefined : data);

      if (res.ok) {
        const row = document.querySelector(`tr[data-order-line-id="${body.order_line}"]`);
        if (row) {
          const line = data.order_line;
          row.querySelector(".qty-received").textContent = line.quantity_received;
          const statusCell = row.querySelector(".line-status");
          statusCell.textContent = STATUS_LABELS[line.status] ?? line.status;
          statusCell.className = "badge line-status status-" + line.status;
        }
      }
    } catch (err) {
      showMessage("error", "Could not reach the server. Check that it is running, then try again.");
    } finally {
      submitButton.disabled = false;
    }

    refreshLog();
  });

  function renderLog(deliveries) {
    if (deliveries.length === 0) {
      logEl.replaceChildren(
        element("li", "empty", "No deliveries yet. Set WEBHOOK_SUBSCRIBER_URL in .env to this server's own /api/demo/webhook-receiver/ endpoint."),
      );
      return;
    }
    const { entries, newCount } = summariseDeliveries(deliveries, seenIds);
    for (const [id, polls] of newMarkers) {
      if (polls <= 1) newMarkers.delete(id);
      else newMarkers.set(id, polls - 1);
    }
    for (const e of entries) if (e.isNew) newMarkers.set(e.delivery.id, NEW_MARKER_POLLS);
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
        const details = element("details");
        details.append(element("summary", "", "Payload"));
        details.append(element("pre", "raw", JSON.stringify(delivery.payload, null, 2)));
        li.append(head, details);
        return li;
      }),
    );
    if (newCount > 0) {
      announcerEl.textContent = announcement(entries.filter((e) => e.isNew).map((e) => e.delivery));
    }
  }

  async function refreshLog() {
    try {
      const res = await fetch("/api/demo/webhook-log/");
      const deliveries = await res.json();
      renderLog(deliveries);
      seenIds = new Set(deliveries.map((d) => d.id));
    } catch (err) {
      logEl.replaceChildren(element("li", "empty", "Could not load the webhook log. It will retry in 2 seconds."));
    }
  }

  refreshLog();
  setInterval(refreshLog, 2000);
}
