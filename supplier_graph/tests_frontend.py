"""
Front-end tests for the demo page (spec: docs/slices/frontend_a11y_spec.md).

The page's script is not executed here (no browser tooling in the
project); these tests guard what can be checked from the rendered HTML.
"""

import json
import re

from django.test import TestCase

from .models import OrderLine, Part, PurchaseOrder, Supplier, SupplierPart

# WCAG 2.x AA, normal text.
AA_MIN_RATIO = 4.5
# The darker of the page's two light backgrounds (white and the log/result panel).
DARKEST_LIGHT_BACKGROUND = "#f6f6f6"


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


class DemoPageTests(TestCase):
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
        self.html = self.client.get("/demo/").content.decode()
        match = re.search(r"<style>(.*?)</style>", self.html, re.S)
        self.css = match.group(1)

    def test_1_every_text_colour_meets_aa(self):
        declarations = re.findall(r"([^{}]+)\{([^{}]*)\}", self.css)
        checked = 0
        for selector, body in declarations:
            for colour in re.findall(r"(?<![-\w])color:\s*(#[0-9a-fA-F]{3,6})", body):
                checked += 1
                ratio = contrast_ratio(colour, DARKEST_LIGHT_BACKGROUND)
                self.assertGreaterEqual(
                    ratio, AA_MIN_RATIO, f"{selector.strip()} {colour} is {ratio:.2f}:1"
                )
        self.assertGreaterEqual(checked, 8)  # guard: the parser really found the colours

    def test_2_hint_colour_is_in_the_style_block(self):
        self.assertIn(".hint", self.css)
        self.assertNotRegex(self.html, r'style="[^"]*color')

    def test_3_status_labels_embedded_and_match_model(self):
        match = re.search(
            r'<script id="status-labels" type="application/json">(.*?)</script>', self.html, re.S
        )
        self.assertIsNotNone(match, "status labels JSON not embedded")
        self.assertEqual(json.loads(match.group(1)), dict(OrderLine.Status.choices))

    def test_4_every_status_has_a_css_rule(self):
        for value in OrderLine.Status.values:
            self.assertRegex(self.css, rf"\.status-{value}\s*\{{")

    def test_5_script_uses_embedded_labels(self):
        self.assertIn('getElementById("status-labels")', self.html)
        self.assertIn("STATUS_LABELS[line.status]", self.html)

    def test_6_rendered_rows_show_display_labels(self):
        for status, line in self.lines.items():
            row = re.search(
                rf'data-order-line-id="{line.id}".*?class="line-status status-{status}">(.*?)</td>',
                self.html,
                re.S,
            )
            self.assertIsNotNone(row, status)
            self.assertEqual(row.group(1), str(OrderLine.Status(status).label))
