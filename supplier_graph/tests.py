"""
Baseline regression tests (spec: docs/slices/test_baseline_spec.md).

These describe what the inherited code does today. All data here is
invented test data, not real suppliers. Expected values come from the
arithmetic in the spec, the README's seed counts, or an independent
HMAC-SHA256 computation.
"""

import hashlib
import hmac
import json
from decimal import Decimal
from io import StringIO
from unittest import mock

import requests
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from rest_framework.test import APITestCase

from .models import (
    CertificationLevel,
    OrderLine,
    Part,
    PurchaseOrder,
    ReceivingEvent,
    Supplier,
    SupplierPart,
    WebhookDeliveryLog,
)
from .webhooks import dispatch_event, generate_signature

SECRET = "test-secret"


def make_order_line(quantity_ordered=10):
    supplier = Supplier.objects.create(name="Test Supplier")
    part = Part.objects.create(sku="TST-1", name="Test part")
    supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
    purchase_order = PurchaseOrder.objects.create(supplier=supplier, po_number="PO-TEST-1")
    return OrderLine.objects.create(
        purchase_order=purchase_order, supplier_part=supplier_part, quantity_ordered=quantity_ordered
    )


@override_settings(WEBHOOK_SUBSCRIBER_URL="")
class ReceivingEventTests(APITestCase):
    url = "/api/receiving-events/"

    def post_event(self, line, quantity, condition="good"):
        return self.client.post(
            self.url,
            {"order_line": line.pk, "quantity": quantity, "condition": condition},
            format="json",
        )

    def test_1_partial_then_full_receipt(self):
        line = make_order_line(10)
        response = self.post_event(line, 4)
        self.assertEqual(response.status_code, 201)
        line.refresh_from_db()
        self.assertEqual((line.quantity_received, line.status), (4, OrderLine.Status.PARTIAL))
        self.assertEqual(response.data["order_line"]["quantity_received"], 4)

        self.post_event(line, 6)
        line.refresh_from_db()
        self.assertEqual((line.quantity_received, line.status), (10, OrderLine.Status.RECEIVED))
        self.assertEqual(ReceivingEvent.objects.filter(order_line=line).count(), 2)

    def test_2_over_receipt_is_received(self):
        line = make_order_line(10)
        self.post_event(line, 12)
        line.refresh_from_db()
        self.assertEqual((line.quantity_received, line.status), (12, OrderLine.Status.RECEIVED))

    def test_3_damaged_and_mismatched_are_flagged(self):
        for condition in ("damaged", "mismatched"):
            with self.subTest(condition=condition):
                line = make_order_line_unique(10)
                self.post_event(line, 3, condition)
                line.refresh_from_db()
                self.assertEqual((line.quantity_received, line.status), (0, OrderLine.Status.FLAGGED))

    def test_4_zero_quantity_rejected(self):
        line = make_order_line(10)
        response = self.post_event(line, 0)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(ReceivingEvent.objects.count(), 0)

    def test_5_unknown_order_line_rejected(self):
        response = self.client.post(self.url, {"order_line": 99999, "quantity": 1}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(ReceivingEvent.objects.count(), 0)


_counter = 0


def make_order_line_unique(quantity_ordered):
    """Like make_order_line but with unique keys, for use more than once in a test."""
    global _counter
    _counter += 1
    supplier = Supplier.objects.create(name=f"Supplier {_counter}")
    part = Part.objects.create(sku=f"SKU-{_counter}", name="Test part")
    supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
    purchase_order = PurchaseOrder.objects.create(supplier=supplier, po_number=f"PO-{_counter}")
    return OrderLine.objects.create(
        purchase_order=purchase_order, supplier_part=supplier_part, quantity_ordered=quantity_ordered
    )


class WebhookDispatchAfterCommitTests(TransactionTestCase):
    """TransactionTestCase so connection.in_atomic_block reflects the view's real transaction."""

    def test_6_dispatch_happens_outside_transaction(self):
        line = make_order_line(10)
        seen = {}

        def fake_dispatch(event_type, data):
            seen["event_type"] = event_type
            seen["in_atomic_block"] = connection.in_atomic_block
            seen["data"] = data

        with mock.patch("supplier_graph.views.dispatch_event", side_effect=fake_dispatch):
            response = self.client.post(
                "/api/receiving-events/",
                {"order_line": line.pk, "quantity": 4, "condition": "good"},
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(seen["event_type"], "order_line.partial")
        self.assertFalse(seen["in_atomic_block"])
        self.assertEqual(seen["data"]["quantity_received"], 4)
        self.assertEqual(seen["data"]["sku"], "TST-1")


class SignatureTests(TestCase):
    def test_8_matches_independent_hmac_and_ignores_key_order(self):
        payload = {"b": 2, "a": {"y": 1, "x": 0}}
        expected = hmac.new(
            SECRET.encode(), json.dumps(payload, sort_keys=True).encode(), hashlib.sha256
        ).hexdigest()
        self.assertEqual(generate_signature(payload, SECRET), expected)
        reordered = {"a": {"x": 0, "y": 1}, "b": 2}
        self.assertEqual(generate_signature(reordered, SECRET), expected)

    def test_8_different_secret_gives_different_signature(self):
        payload = {"a": 1}
        self.assertNotEqual(generate_signature(payload, SECRET), generate_signature(payload, "other"))


class DispatchEventTests(TestCase):
    @override_settings(WEBHOOK_SUBSCRIBER_URL="")
    def test_9_no_url_sends_nothing(self):
        with mock.patch("supplier_graph.webhooks.requests.post") as post:
            dispatch_event("order_line.received", {"a": 1})
        post.assert_not_called()

    @override_settings(WEBHOOK_SUBSCRIBER_URL="http://subscriber.invalid/hook", WEBHOOK_SECRET=SECRET)
    def test_9_sends_signature_and_event_headers(self):
        with mock.patch("supplier_graph.webhooks.requests.post") as post:
            dispatch_event("order_line.received", {"a": 1})
        _, kwargs = post.call_args
        body = {"event_type": "order_line.received", "data": {"a": 1}}
        self.assertEqual(kwargs["json"], body)
        self.assertEqual(kwargs["headers"]["X-Webhook-Event"], "order_line.received")
        self.assertEqual(kwargs["headers"]["X-Webhook-Signature"], generate_signature(body, SECRET))

    @override_settings(WEBHOOK_SUBSCRIBER_URL="http://subscriber.invalid/hook", WEBHOOK_SECRET=SECRET)
    def test_9_network_error_is_swallowed(self):
        with mock.patch(
            "supplier_graph.webhooks.requests.post", side_effect=requests.exceptions.ConnectionError("down")
        ):
            dispatch_event("order_line.received", {"a": 1})  # must not raise


@override_settings(WEBHOOK_SECRET=SECRET)
class WebhookReceiverTests(APITestCase):
    url = "/api/demo/webhook-receiver/"

    def test_10_valid_signature_is_valid_and_logged(self):
        body = {"event_type": "order_line.received", "data": {"a": 1}}
        response = self.client.post(
            self.url, body, format="json", HTTP_X_WEBHOOK_SIGNATURE=generate_signature(body, SECRET)
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["signature_valid"])
        self.assertTrue(WebhookDeliveryLog.objects.get().signature_valid)

    def test_10_tampered_body_is_invalid_and_logged(self):
        body = {"event_type": "order_line.received", "data": {"a": 1}}
        signature = generate_signature(body, SECRET)
        tampered = {"event_type": "order_line.received", "data": {"a": 2}}
        response = self.client.post(self.url, tampered, format="json", HTTP_X_WEBHOOK_SIGNATURE=signature)
        self.assertFalse(response.data["signature_valid"])
        self.assertFalse(WebhookDeliveryLog.objects.get().signature_valid)

    def test_10_log_endpoint_lists_deliveries(self):
        WebhookDeliveryLog.objects.create(event_type="x", payload={}, signature_valid=True)
        response = self.client.get("/api/demo/webhook-log/")
        self.assertEqual(len(response.data), 1)


class KnowledgeGraphTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.part = Part.objects.create(sku="P-1", name="Part one")
        cls.other_part = Part.objects.create(sku="A-0", name="Part zero")
        cls.slow = Supplier.objects.create(name="Slow Co")
        cls.fast = Supplier.objects.create(name="Fast Co")
        SupplierPart.objects.create(
            supplier=cls.slow, part=cls.part, lead_time_days=20, unit_price=Decimal("12.50")
        )
        SupplierPart.objects.create(
            supplier=cls.fast,
            part=cls.part,
            lead_time_days=3,
            certification_level=CertificationLevel.ISO_9001,
        )
        SupplierPart.objects.create(supplier=cls.slow, part=cls.other_part, lead_time_days=7)

    def test_11_suppliers_ordered_by_lead_time_with_two_queries(self):
        with self.assertNumQueries(2):
            response = self.client.get("/api/parts/P-1/suppliers/")
        names = [s["supplier_name"] for s in response.data["suppliers"]]
        self.assertEqual(names, ["Fast Co", "Slow Co"])

    def test_11_exclude_supplier(self):
        response = self.client.get(f"/api/parts/P-1/suppliers/?exclude_supplier={self.fast.pk}")
        names = [s["supplier_name"] for s in response.data["suppliers"]]
        self.assertEqual(names, ["Slow Co"])

    def test_11_unknown_sku_is_404(self):
        self.assertEqual(self.client.get("/api/parts/NOPE/suppliers/").status_code, 404)

    def test_12_certifications_one_row_per_part_by_sku(self):
        with self.assertNumQueries(2):
            response = self.client.get(f"/api/suppliers/{self.slow.pk}/certifications/")
        self.assertEqual([p["part_sku"] for p in response.data["parts"]], ["A-0", "P-1"])

    def test_12_unknown_supplier_is_404(self):
        self.assertEqual(self.client.get("/api/suppliers/99999/certifications/").status_code, 404)

    def test_13_price_is_exact_decimal(self):
        response = self.client.get(f"/api/suppliers/{self.slow.pk}/certifications/")
        prices = {p["part_sku"]: p["unit_price"] for p in response.data["parts"]}
        self.assertEqual(Decimal(prices["P-1"]), Decimal("12.50"))
        self.assertIsNone(prices["A-0"])


class SeedAndDemoPageTests(TestCase):
    def test_14_seed_creates_readme_counts_and_is_idempotent(self):
        for _ in range(2):
            call_command("seed_demo_data", stdout=StringIO())
            self.assertEqual(Supplier.objects.count(), 5)
            self.assertEqual(Part.objects.count(), 10)
            self.assertEqual(SupplierPart.objects.count(), 21)
            self.assertEqual(PurchaseOrder.objects.count(), 3)

    def test_15_demo_page_loads(self):
        self.assertEqual(self.client.get("/demo/").status_code, 200)


class SupplierNoteTests(TransactionTestCase):
    """Spec: docs/slices/supplier_note_spec.md."""

    def submit(self, **extra):
        line = make_order_line(10)
        with mock.patch("supplier_graph.views.dispatch_event") as dispatch:
            response = self.client.post(
                "/api/receiving-events/",
                {"order_line": line.pk, "quantity": 3, "condition": "damaged", **extra},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 201)
        return response, dispatch.call_args.args[1]

    def test_1_and_3_note_is_stored_returned_and_sent(self):
        response, data = self.submit(supplier_note="Crushed corner")
        self.assertEqual(ReceivingEvent.objects.get().supplier_note, "Crushed corner")
        self.assertEqual(response.json()["receiving_event"]["supplier_note"], "Crushed corner")
        self.assertEqual(data["supplier_note"], "Crushed corner")

    def test_2_no_note_sends_empty_string(self):
        _, data = self.submit()
        self.assertEqual(data["supplier_note"], "")


@override_settings(WEBHOOK_SUBSCRIBER_URL="")
class GoodUnitsOnlyTests(APITestCase):
    """Spec: docs/slices/good_units_spec.md."""

    def receive(self, line, *deliveries):
        for quantity, condition in deliveries:
            response = self.client.post(
                "/api/receiving-events/",
                {"order_line": line.pk, "quantity": quantity, "condition": condition},
                format="json",
            )
            self.assertEqual(response.status_code, 201)
        line.refresh_from_db()
        return line.quantity_received, line.status

    def test_1_damaged_units_do_not_count(self):
        line = make_order_line(500)
        self.assertEqual(self.receive(line, (200, "damaged")), (0, OrderLine.Status.FLAGGED))

    def test_2_good_replacement_completes_the_line(self):
        line = make_order_line(500)
        result = self.receive(line, (200, "damaged"), (500, "good"))
        self.assertEqual(result, (500, OrderLine.Status.RECEIVED))
        self.assertEqual(ReceivingEvent.objects.filter(order_line=line).count(), 2)

    def test_3_short_good_delivery_is_partial(self):
        line = make_order_line(500)
        result = self.receive(line, (200, "damaged"), (300, "good"))
        self.assertEqual(result, (300, OrderLine.Status.PARTIAL))

    def test_4_mismatched_units_do_not_count(self):
        line = make_order_line(500)
        result = self.receive(line, (200, "mismatched"), (500, "good"))
        self.assertEqual(result, (500, OrderLine.Status.RECEIVED))

    def test_5_damage_after_completion_flags_the_line(self):
        line = make_order_line(10)
        result = self.receive(line, (10, "good"), (3, "damaged"))
        self.assertEqual(result, (10, OrderLine.Status.FLAGGED))
