"""
Front-end tests for the demo page (specs: docs/slices/frontend_a11y_spec.md
and docs/slices/frontend_polish_spec.md).

The page's script is not executed here. Its pure logic is tested by
Node's test runner (frontend_tests/demo.test.js); these tests guard what
can be checked from the rendered HTML and the static CSS and JS files.
"""

import json
import re
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import TestCase

from .models import (
    OrderLine,
    Part,
    PurchaseOrder,
    ReceivingEvent,
    Supplier,
    SupplierPart,
)
from .tests import SignedIn

# WCAG 2.x AA, normal text.
AA_MIN_RATIO = 4.5
# Background assumed for a colour whose own CSS rule sets none (the darker
# of the page's light backgrounds, so passing here also means passing on white).
DEFAULT_BACKGROUND = "#f6f6f6"


def relative_luminance(hex_colour):
    h = hex_colour.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    channels = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(a, b):
    lighter, darker = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def read_static(name):
    path = finders.find(name)
    assert path, f"static file {name} not found"
    return Path(path).read_text(encoding="utf-8")


class DemoPageTests(SignedIn, TestCase):
    @classmethod
    def setUpTestData(cls):
        supplier = Supplier.objects.create(name="Test Supplier")
        part = Part.objects.create(sku="TST-1", name="Test part")
        supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
        purchase_order = PurchaseOrder.objects.create(supplier=supplier, po_number="PO-TEST-1")
        cls.lines = {
            status: OrderLine.objects.create(
                purchase_order=purchase_order,
                supplier_part=supplier_part,
                quantity_ordered=10,
                status=status,
            )
            for status in OrderLine.Status.values
        }

    def setUp(self):
        super().setUp()
        self.html = self.client.get("/demo/").content.decode()
        self.css = read_static("supplier_graph/demo.css")
        self.js = read_static("supplier_graph/demo.js")

    def test_1_every_colour_pair_meets_aa(self):
        checked = 0
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css):
            colours = re.findall(r"(?<![-\w])color:\s*(#[0-9a-fA-F]{3,6})", body)
            background = re.search(r"background(?:-color)?:\s*(#[0-9a-fA-F]{3,6})", body)
            for colour in colours:
                checked += 1
                bg = background.group(1) if background else DEFAULT_BACKGROUND
                ratio = contrast_ratio(colour, bg)
                self.assertGreaterEqual(
                    ratio, AA_MIN_RATIO, f"{selector.strip()}: {colour} on {bg} is {ratio:.2f}:1"
                )
        self.assertGreaterEqual(checked, 15)  # guard: the parser really found the colours

    def test_2_static_files_linked_and_no_inline_colour(self):
        self.assertRegex(self.html, r'<link rel="stylesheet" href="/static/supplier_graph/demo\.css">')
        self.assertRegex(self.html, r'<script src="/static/supplier_graph/demo\.js"')
        self.assertNotIn("<style", self.html)
        self.assertNotRegex(self.html, r'style="[^"]*color')

    def test_3_status_labels_and_css_rules(self):
        match = re.search(
            r'<script id="status-labels" type="application/json">(.*?)</script>', self.html, re.S
        )
        self.assertIsNotNone(match, "status labels JSON not embedded")
        self.assertEqual(json.loads(match.group(1)), dict(OrderLine.Status.choices))
        for value in OrderLine.Status.values:
            self.assertRegex(self.css, rf"\.status-{value}\s*\{{")
        for cls in ("badge-ok", "badge-bad"):
            self.assertRegex(self.css, rf"\.{cls}\s*\{{")
        self.assertIn("STATUS_LABELS[", self.js)
        self.assertIn('getElementById("status-labels")', self.js)

    def test_4_script_never_uses_inner_html(self):
        self.assertNotIn("innerHTML", self.js)

    def test_5_message_regions_exist(self):
        self.assertRegex(self.html, r'id="message"[^>]*role="status"')
        # errors are announced assertively, other messages politely
        self.assertRegex(self.js, r'setAttribute\("role",\s*kind === "error" \? "alert" : "status"\)')
        self.assertRegex(self.html, r'id="announcer"[^>]*aria-live="polite"')

    def test_6_viewport_and_status_badges(self):
        self.assertIn('<meta name="viewport"', self.html)
        for status, line in self.lines.items():
            row = re.search(
                rf'data-order-line-id="{line.id}".*?'
                rf'<span class="badge line-status status-{status}">(.*?)</span>',
                self.html,
                re.S,
            )
            self.assertIsNotNone(row, status)
            self.assertEqual(row.group(1), str(OrderLine.Status(status).label))


class SupplierNoteFieldTests(SignedIn, TestCase):
    """Case 4 of docs/slices/supplier_note_spec.md."""

    def test_4_form_and_script_use_supplier_note(self):
        html = self.client.get("/demo/").content.decode()
        self.assertIn('name="supplier_note"', html)
        self.assertIn("Note to supplier", html)
        script = Path(finders.find("supplier_graph/demo.js")).read_text(encoding="utf-8")
        self.assertIn("supplier_note: form.supplier_note.value", script)


class RedesignTests(SignedIn, TestCase):
    """Cases 6-8 of docs/slices/ui_redesign_spec.md."""

    @classmethod
    def setUpTestData(cls):
        supplier = Supplier.objects.create(name="Test Supplier")
        part = Part.objects.create(sku="TST-1", name="Test part")
        supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
        purchase_order = PurchaseOrder.objects.create(supplier=supplier, po_number="PO-TEST-1")
        for status, received in (("pending", 0), ("pending", 0), ("flagged", 4)):
            OrderLine.objects.create(
                purchase_order=purchase_order,
                supplier_part=supplier_part,
                quantity_ordered=10,
                quantity_received=received,
                status=status,
            )

    def setUp(self):
        super().setUp()
        self.html = self.client.get("/demo/").content.decode()

    def test_6_counts_progress_and_receive_buttons(self):
        for status, count in (("all", 3), ("pending", 2), ("partial", 0), ("received", 0), ("flagged", 1)):
            self.assertRegex(self.html, rf'data-filter="{status}"[^>]*>\s*<strong[^>]*>{count}</strong>')
        self.assertEqual(len(re.findall(r'<progress [^>]*max="10"', self.html)), 3)
        self.assertRegex(self.html, r'<progress [^>]*value="4"')
        self.assertEqual(len(re.findall(r'aria-label="Receive PO-TEST-1 TST-1"', self.html)), 3)

    def test_7_form_controls(self):
        for value in ("good", "damaged", "mismatched"):
            self.assertRegex(self.html, rf'<input type="radio" name="condition" value="{value}"')
        self.assertRegex(self.html, r'<input type="search" id="line-search"')
        self.assertIn('id="line-summary"', self.html)

    def test_8_phone_layout_and_hidden(self):
        css = read_static("supplier_graph/demo.css")
        self.assertRegex(css, r"@media \(max-width: \d+px\)")
        self.assertIn("content: attr(data-label)", css)
        self.assertRegex(css, r"\[hidden\]\s*\{\s*display:\s*none\s*!important")

    def test_9_log_heading_says_which_way_webhooks_go(self):
        self.assertIn("Webhooks to suppliers (simulated)", self.html)
        self.assertIn("Received by a stand-in subscriber inside this app, not by a real supplier.", self.html)


class OverDeliveryDialogTests(SignedIn, TestCase):
    """Case 3 of docs/slices/over_delivery_spec.md, as far as it shows in the files."""

    def test_3_page_has_a_dialog_with_cancel_first(self):
        html = self.client.get("/demo/").content.decode()
        self.assertRegex(html, r'<dialog id="over-dialog" aria-labelledby="over-title" aria-describedby="over-text">')
        self.assertRegex(html, r'<button value="cancel" autofocus>Cancel</button>\s*<button value="record"')
        script = read_static("supplier_graph/demo.js")
        self.assertIn("showModal()", script)
        self.assertIn('returnValue = ""', script)

        # The script is not run here, so these only guard the wiring against being dropped.
        self.assertIn('overDialog.returnValue === "record"', script)
        self.assertIn("!(await confirmOver(warning))", script)
        self.assertIn('mark.hidden = mark.textContent === ""', script)


class FailedWebhookListTests(SignedIn, TestCase):
    """Case 7 of docs/slices/webhook_retries_spec.md."""

    def test_7_page_has_the_list_and_the_script_resends(self):
        html = self.client.get("/demo/").content.decode()
        self.assertRegex(html, r'<div id="failed" class="failed" hidden>\s*<h3>Not delivered</h3>')
        script = read_static("supplier_graph/demo.js")
        self.assertIn('fetch("/api/demo/failed-webhooks/")', script)
        self.assertIn("/resend/", script)


class OrderStatusOnDeskTests(SignedIn, TestCase):
    """Case 8 of docs/slices/order_status_spec.md."""

    def test_8_desk_shows_and_updates_the_order_status(self):
        supplier = Supplier.objects.create(name="Test Supplier")
        part = Part.objects.create(sku="TST-1", name="Test part")
        supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
        order = PurchaseOrder.objects.create(supplier=supplier, po_number="PO-TEST-1", status="partial")
        OrderLine.objects.create(purchase_order=order, supplier_part=supplier_part, quantity_ordered=10)

        html = self.client.get("/demo/").content.decode()
        self.assertIn('Order: <span class="order-status">Partially received</span>', html)

        # The script is not run here, so this only guards the wiring against being dropped.
        script = read_static("supplier_graph/demo.js")
        self.assertIn("updateOrderStatus(data.purchase_order)", script)
        self.assertIn("other.dataset.po === order.po_number", script)


class OtherSuppliersTests(SignedIn, TestCase):
    """Cases 1, 2 and 6 of docs/slices/other_suppliers_spec.md."""

    @classmethod
    def setUpTestData(cls):
        suppliers = [Supplier.objects.create(name=f"Supplier {n}") for n in (1, 2, 3)]
        shared = Part.objects.create(sku="TST-1", name="Shared part")
        lonely = Part.objects.create(sku="TST-2", name="Lonely part")
        order = PurchaseOrder.objects.create(supplier=suppliers[0], po_number="PO-TEST-1")
        for supplier in suppliers:
            SupplierPart.objects.create(supplier=supplier, part=shared, lead_time_days=5)
        SupplierPart.objects.create(supplier=suppliers[0], part=lonely, lead_time_days=5)
        for supplier_part in suppliers[0].supplier_parts.all():
            OrderLine.objects.create(purchase_order=order, supplier_part=supplier_part, quantity_ordered=10)
        cls.current = suppliers[0]

    def test_1_and_2_each_line_says_how_many_others(self):
        with self.assertNumQueries(4):  # session, user, lines, supplier terms
            html = self.client.get("/demo/").content.decode()
        self.assertEqual(len(re.findall(r'class="others"', html)), 1)
        self.assertRegex(html, r'aria-label="Who else supplies Shared part\? 2 others"')
        self.assertIn("Who else supplies this? (2)", html)
        self.assertIn("No other supplier on file", html)
        self.assertIn(f'data-supplier-id="{self.current.pk}"', html)

    def test_6_window_closes_and_reports_failure(self):
        html = self.client.get("/demo/").content.decode()
        self.assertRegex(html, r'<dialog id="suppliers-dialog" aria-labelledby="suppliers-title">')
        self.assertRegex(html, r'<form method="dialog"[^>]*>\s*<button[^>]*>Close</button>')
        # The script is not run here, so these only guard the wiring against being dropped.
        script = read_static("supplier_graph/demo.js")
        self.assertIn("suppliersDialog.showModal()", script)
        self.assertIn("Could not load suppliers.", script)


class SignedInDeskTests(SignedIn, TestCase):
    """Case 7 of docs/slices/require_login_spec.md."""

    def test_7_desk_says_who_is_signed_in_and_sends_the_token(self):
        html = self.client.get("/demo/").content.decode()
        self.assertIn("Signed in as <strong>clerk</strong>", html)
        self.assertRegex(html, r'<form method="post" action="/logout/"[^>]*>\s*<input[^>]*name="csrfmiddlewaretoken"')
        # The script is not run here, so this only guards the wiring against being dropped.
        script = read_static("supplier_graph/demo.js")
        self.assertEqual(script.count('"X-CSRFToken": csrfToken()'), 4)


class DeliveryHistoryOnDeskTests(SignedIn, TestCase):
    """Cases 6-8 of docs/slices/delivery_history_spec.md."""

    @classmethod
    def setUpTestData(cls):
        supplier = Supplier.objects.create(name="Test Supplier")
        order = PurchaseOrder.objects.create(supplier=supplier, po_number="PO-TEST-1")
        lines = []
        for number in (1, 2):
            part = Part.objects.create(sku=f"TST-{number}", name=f"Part {number}")
            supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
            lines.append(OrderLine.objects.create(purchase_order=order, supplier_part=supplier_part, quantity_ordered=10))
        for _ in range(2):
            ReceivingEvent.objects.create(order_line=lines[0], quantity=1)

    def test_6_each_line_says_how_many_deliveries(self):
        with self.assertNumQueries(4):  # session, user, lines, supplier terms
            html = self.client.get("/demo/").content.decode()
        buttons = re.findall(r'<button[^>]*class="history"[^>]*>[^<]*</button>', html)
        self.assertEqual(len(buttons), 2)
        self.assertIn("Delivery history (2)", buttons[0])
        self.assertNotIn(" hidden", buttons[0])
        self.assertIn(" hidden", buttons[1])
        empties = re.findall(r'<span class="part-meta no-history"[^>]*>No deliveries yet</span>', html)
        self.assertIn(" hidden", empties[0])
        self.assertNotIn(" hidden", empties[1])

    def test_7_and_8_window_and_wiring(self):
        html = self.client.get("/demo/").content.decode()
        self.assertRegex(html, r'<dialog id="history-dialog" aria-labelledby="history-title">')
        self.assertEqual(len(re.findall(r'<button value="close"(?: autofocus)?>Close</button>', html)), 2)
        # The script is not run here, so these only guard the wiring against being dropped.
        script = read_static("supplier_graph/demo.js")
        self.assertIn("historyDialog.showModal()", script)
        self.assertIn("Could not load the delivery history.", script)
        self.assertIn("setDeliveryCount(row, Number(row.dataset.deliveries) + 1)", script)
        self.assertIn("[hidden] { display: none !important; }", read_static("supplier_graph/demo.css"))


class DoubleSubmitOnDeskTests(SignedIn, TestCase):
    """Cases 7 and 8 of docs/slices/double_submit_spec.md."""

    def test_7_and_8_wiring(self):
        # The script is not run here, so this only guards the wiring against being dropped.
        script = read_static("supplier_graph/demo.js")
        self.assertIn("body.submission_id = ids.idFor(details)", script)
        self.assertIn("ids.settle(details)", script)
        self.assertRegex(script, r'catch \(err\) \{\s*showMessage\("error", NO_ANSWER\);')
        self.assertIn('res.ok && data === null) showMessage("error", NO_ANSWER)', script)


class CorrectDeliveryOnDeskTests(TestCase):
    """Cases 12 and 13 of docs/slices/correct_delivery_spec.md."""

    def test_12_the_window_can_cancel_and_marks_what_was_cancelled(self):
        script = read_static("supplier_graph/demo.js")
        self.assertIn("/api/receiving-events/${delivery.id}/cancel/", script)
        self.assertIn('"Cancel this delivery"', script)
        self.assertIn('"delivery is-cancelled"', script)
        self.assertIn("cancellationLines(delivery.cancellations)", script)
        self.assertIn("delivery.can_cancel ? cancelControls(row, delivery)", script)
        self.assertIn(".is-cancelled", read_static("supplier_graph/demo.css"))

    def test_13_the_desk_updates_after_cancelling(self):
        script = read_static("supplier_graph/demo.js")
        handler = script[script.index("async function cancelDelivery") : script.index("function deliveryEntry")]
        self.assertIn("changeApplied(row, data, request", handler)
        handler += script[script.index("async function changeApplied") : script.index("async function restoreDelivery")]
        for call in ("updateRow(row, data.order_line)", "updateOrderStatus(data.purchase_order)",
                     "updateCounts()", "applyFilter()", "selectLine()", "showHistory(row)", "refreshLog()"):
            self.assertIn(call, handler)
        self.assertIn('"X-CSRFToken": csrfToken()', handler)


class RestoreDeliveryOnDeskTests(TestCase):
    """Case 8 of docs/slices/restore_delivery_spec.md."""

    def test_8_the_window_offers_restore_to_supervisors(self):
        script = read_static("supplier_graph/demo.js")
        self.assertIn("/api/receiving-events/${delivery.id}/restore/", script)
        self.assertIn("if (canRestore) li.append(restoreControls(row, delivery));", script)
        self.assertIn("deliveryEntry(row, delivery, can_restore)", script)
        self.assertIn("cancellationLines(delivery.cancellations)", script)
        handler = script[script.index("async function restoreDelivery") : script.index("function restoreControls")]
        self.assertIn('"X-CSRFToken": csrfToken()', handler)
        self.assertIn("changeApplied(row, data, request", handler)


class OwnCancelOnDeskTests(TestCase):
    """Case 6 of docs/slices/own_cancel_spec.md."""

    def test_own_6_button_or_who_can(self):
        script = read_static("supplier_graph/demo.js")
        self.assertIn("delivery.can_cancel", script)
        self.assertIn("whoCanCancel(delivery.received_by)", script)


class SupplierWarningOnDeskTests(SignedIn, TestCase):
    """Case 7 of docs/slices/supplier_warning_spec.md."""

    def test_warning_7_at_the_top_with_a_link_to_resend(self):
        html = self.client.get("/demo/").content.decode()
        self.assertRegex(html, r'<div role="status">\s*<div id="delivery-warning" class="delivery-warning" hidden>')
        self.assertIn('href="#failed"', html)
        self.assertLess(html.index('id="delivery-warning"'), html.index('class="tiles"'))
        script = read_static("supplier_graph/demo.js")
        self.assertIn('fetch("/api/demo/delivery-warning/")', script)
        self.assertIn("setInterval(refreshWarning, 2000)", script)
        self.assertIn('warningEl.hidden = text === "";', script)


class HistoryFocusTests(SignedIn, TestCase):
    """Opening the history must not focus its empty status line, which draws a stray outline."""

    def test_the_close_button_takes_focus(self):
        html = self.client.get("/demo/").content.decode()
        dialog = html[html.index('<dialog id="history-dialog"') :]
        self.assertIn('<button value="close" autofocus>', dialog[: dialog.index("</dialog>")])


class CompactDeskTests(SignedIn, TestCase):
    """Cases 2 to 4 of docs/slices/compact_desk_spec.md. Cases 1 and 5 are measured in a browser."""

    def setUp(self):
        super().setUp()
        supplier = Supplier.objects.create(name="Acme")
        part = Part.objects.create(sku="SKU-1", name="Bolt")
        link = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=1)
        order = PurchaseOrder.objects.create(po_number="PO-1", supplier=supplier)
        OrderLine.objects.create(purchase_order=order, supplier_part=link, quantity_ordered=5)

    def block(self, name):
        html = self.client.get("/demo/").content.decode()
        match = re.search(rf'<div class="{name}">(.*?)</div>', html, re.DOTALL)
        self.assertIsNotNone(match, name)
        return match.group(1)

    def test_2_order_status_and_suppliers_share_a_row(self):
        block = self.block("line-extra")
        self.assertIn('class="order-status"', block)
        self.assertIn("No other supplier on file", block)

    def test_3_count_and_history_share_a_row(self):
        block = self.block("progress-line")
        self.assertIn('class="qty-received"', block)
        self.assertIn('class="history"', block)

    def test_4_row_buttons_are_big_enough_to_hit(self):
        css = read_static("supplier_graph/demo.css")
        rule = r"button\.others, button\.history \{[^}]*?min-height: ([\d.]+)rem"
        desk, phone = (float(value) * 16 for value in re.findall(rule, css))
        self.assertGreaterEqual(desk, 24)
        self.assertGreaterEqual(phone, 44)


class MessagesInViewTests(TestCase):
    """docs/slices/messages_in_view_spec.md. These guard the wiring; positions are measured in a browser."""

    def setUp(self):
        self.script = read_static("supplier_graph/demo.js")
        self.css = read_static("supplier_graph/demo.css")

    def function(self, name):
        start = self.script.index(f"function {name}(")
        return self.script[start : self.script.index("\n  }", start)]

    def test_1_submit_result_is_scrolled_into_view(self):
        self.assertIn('messageEl.scrollIntoView({ block: "nearest" })', self.function("showMessage"))

    def test_2_and_3_cancel_and_restore_errors_are_scrolled_into_view(self):
        self.assertIn('problem.scrollIntoView({ block: "nearest" })', self.function("showProblem"))
        self.assertIn("showProblem(problem, cancelError(", self.function("cancelDelivery"))
        self.assertIn("showProblem(problem, restoreError(", self.function("restoreDelivery"))

    def test_2_and_3_errors_stop_above_the_close_bar(self):
        margin = re.search(r"\.delivery \.cancel-problem \{[^}]*scroll-margin-bottom: ([\d.]+)rem", self.css)
        # The bar is a 2.75rem button with 0.75rem above and below it.
        self.assertIsNotNone(margin)
        self.assertGreaterEqual(float(margin.group(1)), 4.25)
