"""
Baseline regression tests (spec: docs/slices/test_baseline_spec.md).

These describe what the inherited code does today. All data here is
invented test data, not real suppliers. Expected values come from the
arithmetic in the spec, the README's seed counts, or an independent
HMAC-SHA256 computation.
"""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

import requests
from django.contrib.auth import authenticate
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import (
    CertificationLevel,
    DeliveryCancellation,
    OrderLine,
    OutboundWebhook,
    Part,
    PurchaseOrder,
    ReceivingEvent,
    RetryHeartbeat,
    SignInAttempts,
    Supplier,
    SupplierPart,
    WebhookDeliveryLog,
)
from .serializers import ReceivingEventCreateSerializer
from .webhooks import (
    claim,
    dispatch_event,
    generate_signature,
    send_outbound,
    supplier_secret,
)

SECRET = "test-secret"


def expected_secret(supplier_id):
    """The spec's formula, computed here independently of the code under test."""
    return hmac.new(SECRET.encode(), f"supplier:{supplier_id}".encode(), hashlib.sha256).hexdigest()


class SignedIn:
    """For tests of things that need a login (D-054)."""

    def setUp(self):
        super().setUp()
        sign_in(self.client)


def sign_in(client):
    client.force_login(User.objects.get_or_create(username="clerk")[0])


def make_order_line(quantity_ordered=10):
    supplier = Supplier.objects.create(name="Test Supplier")
    part = Part.objects.create(sku="TST-1", name="Test part")
    supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
    purchase_order = PurchaseOrder.objects.create(supplier=supplier, po_number="PO-TEST-1")
    return OrderLine.objects.create(
        purchase_order=purchase_order, supplier_part=supplier_part, quantity_ordered=quantity_ordered
    )


class ReceivingEventTests(SignedIn, APITestCase):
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


class WebhookDispatchAfterCommitTests(SignedIn, TransactionTestCase):
    """TransactionTestCase so connection.in_atomic_block reflects the view's real transaction."""

    def test_6_dispatch_happens_outside_transaction(self):
        line = make_order_line(10)
        seen = {}

        def fake_dispatch(event_type, data, **_):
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
    url = "http://subscriber.invalid/hook"

    def test_9_no_url_sends_nothing(self):
        with mock.patch("supplier_graph.webhooks.requests.post") as post:
            dispatch_event("order_line.received", {"a": 1}, url="", secret=SECRET)
        post.assert_not_called()

    def test_9_sends_signature_and_event_headers(self):
        with mock.patch("supplier_graph.webhooks.requests.post", return_value=mock.Mock(status_code=200)) as post:
            dispatch_event("order_line.received", {"a": 1}, url=self.url, secret=SECRET)
        args, kwargs = post.call_args
        body = {"event_type": "order_line.received", "data": {"a": 1}}
        self.assertEqual(args[0], self.url)
        self.assertEqual(kwargs["json"], body)
        self.assertEqual(kwargs["headers"]["X-Webhook-Event"], "order_line.received")
        self.assertEqual(kwargs["headers"]["X-Webhook-Signature"], generate_signature(body, SECRET))

    def test_9_network_error_is_swallowed(self):
        with mock.patch(
            "supplier_graph.webhooks.requests.post", side_effect=requests.exceptions.ConnectionError("down")
        ):
            dispatch_event("order_line.received", {"a": 1}, url=self.url, secret=SECRET)  # must not raise


@override_settings(WEBHOOK_SECRET=SECRET)
class WebhookReceiverTests(SignedIn, APITestCase):
    body = {"event_type": "order_line.received", "data": {"a": 1}}

    def setUp(self):
        super().setUp()
        self.supplier = Supplier.objects.create(name="Receiver Co")
        self.other = Supplier.objects.create(name="Other Co")

    def deliver(self, body, signed_by, to=None):
        return self.client.post(
            f"/api/demo/webhook-receiver/{to or self.supplier.pk}/",
            body,
            format="json",
            HTTP_X_WEBHOOK_SIGNATURE=generate_signature(self.body, expected_secret(signed_by.pk)),
        )

    def test_10_valid_signature_is_valid_and_logged_for_the_supplier(self):
        response = self.deliver(self.body, self.supplier)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["signature_valid"])
        entry = WebhookDeliveryLog.objects.get()
        self.assertEqual((entry.signature_valid, entry.supplier), (True, self.supplier))

    def test_10_tampered_body_is_invalid_and_logged(self):
        tampered = {"event_type": "order_line.received", "data": {"a": 2}}
        response = self.deliver(tampered, self.supplier)
        self.assertFalse(response.data["signature_valid"])
        self.assertFalse(WebhookDeliveryLog.objects.get().signature_valid)

    def test_10_another_suppliers_signature_is_invalid(self):
        self.assertFalse(self.deliver(self.body, self.other).data["signature_valid"])

    def test_10_unknown_supplier_is_404(self):
        self.assertEqual(self.deliver(self.body, self.supplier, to=99999).status_code, 404)
        self.assertEqual(WebhookDeliveryLog.objects.count(), 0)

    def test_10_log_endpoint_names_the_supplier(self):
        WebhookDeliveryLog.objects.create(event_type="x", payload={}, signature_valid=True)
        WebhookDeliveryLog.objects.create(
            event_type="y", payload={}, signature_valid=True, supplier=self.supplier
        )
        with self.assertNumQueries(3):
            response = self.client.get("/api/demo/webhook-log/")
        names = {d["event_type"]: d["supplier_name"] for d in response.data}
        self.assertEqual(names, {"x": None, "y": "Receiver Co"})


@override_settings(WEBHOOK_SECRET=SECRET)
class SupplierWebhookTests(SignedIn, TransactionTestCase):
    """Spec: docs/slices/supplier_webhooks_spec.md."""

    def receive(self, line):
        answered = mock.Mock(status_code=200)
        with mock.patch("supplier_graph.webhooks.requests.post", return_value=answered) as post:
            response = self.client.post(
                "/api/receiving-events/",
                {"order_line": line.pk, "quantity": 4, "condition": "good"},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 201)
        return post

    def test_1_goes_only_to_the_orders_supplier(self):
        line = make_order_line_unique(10)
        other = make_order_line_unique(10)
        for row, url in ((line, "http://a.invalid/hook"), (other, "http://b.invalid/hook")):
            row.purchase_order.supplier.webhook_url = url
            row.purchase_order.supplier.save()
        post = self.receive(line)
        post.assert_called_once()
        args, kwargs = post.call_args
        self.assertEqual(args[0], "http://a.invalid/hook")
        secret = expected_secret(line.purchase_order.supplier_id)
        self.assertEqual(kwargs["headers"]["X-Webhook-Signature"], generate_signature(kwargs["json"], secret))

    def test_2_no_url_sends_nothing_but_records(self):
        post = self.receive(make_order_line(10))
        post.assert_not_called()
        self.assertEqual(ReceivingEvent.objects.count(), 1)

    def test_3_each_supplier_has_its_own_secret(self):
        self.assertEqual(supplier_secret(1), expected_secret(1))
        self.assertNotEqual(supplier_secret(1), supplier_secret(2))

    def test_7_seed_sets_each_url_without_overwriting(self):
        Supplier.objects.create(name="Titan Alloys", webhook_url="http://real.invalid/hook")
        call_command("seed_demo_data", stdout=StringIO())
        for supplier in Supplier.objects.all():
            own = f"http://127.0.0.1:8000/api/demo/webhook-receiver/{supplier.pk}/"
            expected = "http://real.invalid/hook" if supplier.name == "Titan Alloys" else own
            self.assertEqual(supplier.webhook_url, expected)


class KnowledgeGraphTests(APITestCase):
    def setUp(self):
        # Signed in without session queries, so the query counts below measure the views alone.
        self.client.force_authenticate(User(username="clerk"))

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


class SeedAndDemoPageTests(SignedIn, TestCase):
    def test_14_seed_creates_readme_counts_and_is_idempotent(self):
        for _ in range(2):
            call_command("seed_demo_data", stdout=StringIO())
            self.assertEqual(Supplier.objects.count(), 5)
            self.assertEqual(Part.objects.count(), 10)
            self.assertEqual(SupplierPart.objects.count(), 21)
            self.assertEqual(PurchaseOrder.objects.count(), 3)

    def test_15_demo_page_loads(self):
        self.assertEqual(self.client.get("/demo/").status_code, 200)


class SupplierNoteTests(SignedIn, TransactionTestCase):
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


class GoodUnitsOnlyTests(SignedIn, APITestCase):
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


class OverDeliveryTests(SignedIn, APITestCase):
    """Spec: docs/slices/over_delivery_spec.md."""

    # (received before, quantity, condition, received after, quantity_over), 500 ordered.
    EXAMPLES = (
        (0, 700, "good", 700, 200),
        (300, 200, "good", 500, 0),
        (500, 1, "good", 501, 1),
        (0, 700, "damaged", 0, 0),
        (700, 50, "damaged", 700, 200),
    )

    def test_1_webhook_says_how_many_are_over(self):
        line = make_order_line(500)
        for before, quantity, condition, after, over in self.EXAMPLES:
            with self.subTest(before=before, quantity=quantity, condition=condition):
                OrderLine.objects.filter(pk=line.pk).update(quantity_received=before)
                with (
                    mock.patch("supplier_graph.views.dispatch_event") as dispatch,
                    self.captureOnCommitCallbacks(execute=True),
                ):
                    response = self.client.post(
                        "/api/receiving-events/",
                        {"order_line": line.pk, "quantity": quantity, "condition": condition},
                        format="json",
                    )
                self.assertEqual(response.status_code, 201)
                data = dispatch.call_args.args[1]
                self.assertEqual((data["quantity_received"], data["quantity_over"]), (after, over))

    def test_4_page_marks_only_lines_that_are_over(self):
        over = make_order_line_unique(500)
        exact = make_order_line_unique(500)
        OrderLine.objects.filter(pk=over.pk).update(quantity_received=700)
        OrderLine.objects.filter(pk=exact.pk).update(quantity_received=500)
        html = self.client.get("/demo/").content.decode()
        self.assertEqual(html.count('<span class="over-mark">200 over</span>'), 1)
        self.assertEqual(html.count('<span class="over-mark" hidden></span>'), 1)


class ConcurrentDeliveryTests(SignedIn, APITestCase):
    """Spec: docs/slices/lost_updates_spec.md."""

    def receive_after_another_delivery(self, condition):
        """Another 100 good units are saved after the view has read the line."""
        line = make_order_line(500)
        save = ReceivingEventCreateSerializer.save

        def save_after_other(serializer, **kwargs):
            OrderLine.objects.filter(pk=line.pk).update(quantity_received=100)
            return save(serializer, **kwargs)

        with (
            mock.patch.object(ReceivingEventCreateSerializer, "save", save_after_other),
            mock.patch("supplier_graph.views.dispatch_event") as dispatch,
        ):
            response = self.client.post(
                "/api/receiving-events/",
                {"order_line": line.pk, "quantity": 100, "condition": condition},
                format="json",
            )
        self.assertEqual(response.status_code, 201)
        line.refresh_from_db()
        return line, dispatch.call_args.args[1]

    def test_1_both_good_deliveries_count(self):
        line, data = self.receive_after_another_delivery("good")
        self.assertEqual((line.quantity_received, line.status), (200, OrderLine.Status.PARTIAL))
        self.assertEqual(data["quantity_received"], 200)

    def test_2_damaged_delivery_does_not_overwrite_the_total(self):
        line, data = self.receive_after_another_delivery("damaged")
        self.assertEqual((line.quantity_received, line.status), (100, OrderLine.Status.FLAGGED))
        self.assertEqual(data["quantity_received"], 100)


@override_settings(WEBHOOK_SECRET=SECRET)
class WebhookRetryTests(SignedIn, TransactionTestCase):
    """Spec: docs/slices/webhook_retries_spec.md."""

    url = "http://supplier.invalid/hook"
    unreachable = requests.exceptions.ConnectionError("down")

    def make_line(self, url=url):
        line = make_order_line_unique(10)
        Supplier.objects.filter(pk=line.purchase_order.supplier_id).update(webhook_url=url)
        return line

    def receive(self, line, **post_behaviour):
        with mock.patch("supplier_graph.webhooks.requests.post", **post_behaviour) as post:
            response = self.client.post(
                "/api/receiving-events/",
                {"order_line": line.pk, "quantity": 4, "condition": "good"},
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 201)
        return post

    def answering(self, code):
        return {"return_value": mock.Mock(ok=code < 400, status_code=code)}

    def state(self):
        record = OutboundWebhook.objects.get()
        return record.status, record.attempts

    def test_1_answered_is_delivered(self):
        self.receive(self.make_line(), **self.answering(200))
        self.assertEqual(self.state(), ("delivered", 1))
        self.assertEqual(self.client.get("/api/demo/failed-webhooks/").json(), [])

    def test_2_error_answer_is_failed_and_listed(self):
        self.receive(self.make_line(), **self.answering(500))
        self.assertEqual(self.state(), ("failed", 1))
        (item,) = self.client.get("/api/demo/failed-webhooks/").json()
        self.assertEqual(item["error"], "The supplier's system answered with error 500.")
        self.assertEqual(item["event_type"], "order_line.partial")

    def test_2_unreachable_is_failed_and_the_receipt_stays(self):
        line = self.make_line()
        self.receive(line, side_effect=self.unreachable)
        self.assertEqual(self.state(), ("failed", 1))
        self.assertEqual(OutboundWebhook.objects.get().last_error, "Could not reach the supplier's system.")
        line.refresh_from_db()
        self.assertEqual(line.quantity_received, 4)

    def test_3_record_is_claimed_before_the_send(self):
        seen = {}

        def look(*args, **kwargs):
            seen["state"] = self.state()
            seen["in_atomic_block"] = connection.in_atomic_block
            return mock.Mock(ok=True, status_code=200)

        self.receive(self.make_line(), side_effect=look)
        self.assertEqual(seen, {"state": ("sending", 0), "in_atomic_block": False})

    def test_3_record_is_rolled_back_with_the_receipt(self):
        line = self.make_line()
        with (
            mock.patch.object(OutboundWebhook.objects, "create", side_effect=RuntimeError("disk")),
            self.assertRaises(RuntimeError),
        ):
            self.receive(line)
        line.refresh_from_db()
        self.assertEqual((line.quantity_received, ReceivingEvent.objects.count()), (0, 0))

    def test_auto_4_first_send_skips_a_webhook_already_claimed(self):
        with mock.patch("supplier_graph.views.claim", return_value=False):
            post = self.receive(self.make_line())
        post.assert_not_called()

    def test_4_no_url_no_record(self):
        self.receive(self.make_line(url=""))
        self.assertEqual(OutboundWebhook.objects.count(), 0)

    def resend(self, pk, **post_behaviour):
        with mock.patch("supplier_graph.webhooks.requests.post", **post_behaviour) as post:
            response = self.client.post(f"/api/demo/failed-webhooks/{pk}/resend/")
        return response, post

    def test_5_resend_uses_same_body_and_current_url(self):
        line = self.make_line()
        first = self.receive(line, side_effect=self.unreachable)
        Supplier.objects.filter(pk=line.purchase_order.supplier_id).update(webhook_url="http://fixed.invalid/hook")
        record = OutboundWebhook.objects.get()
        response, post = self.resend(record.pk, **self.answering(200))
        self.assertEqual((response.status_code, response.json()["delivered"]), (200, True))
        args, kwargs = post.call_args
        self.assertEqual(args[0], "http://fixed.invalid/hook")
        self.assertEqual(kwargs["json"], first.call_args.kwargs["json"])
        secret = expected_secret(line.purchase_order.supplier_id)
        self.assertEqual(kwargs["headers"]["X-Webhook-Signature"], generate_signature(kwargs["json"], secret))
        self.assertEqual(self.state(), ("delivered", 2))

        again, post = self.resend(record.pk)
        self.assertEqual(again.status_code, 404)
        post.assert_not_called()

    def test_5_failed_resend_says_why(self):
        self.receive(self.make_line(), side_effect=self.unreachable)
        response, _ = self.resend(OutboundWebhook.objects.get().pk, **self.answering(503))
        self.assertEqual(
            response.json(), {"delivered": False, "error": "The supplier's system answered with error 503."}
        )
        self.assertEqual(self.state(), ("failed", 2))

    def test_5_resend_without_url_is_not_counted(self):
        line = self.make_line()
        self.receive(line, side_effect=self.unreachable)
        Supplier.objects.filter(pk=line.purchase_order.supplier_id).update(webhook_url="")
        response, post = self.resend(OutboundWebhook.objects.get().pk)
        self.assertEqual(response.json()["error"], "This supplier has no webhook URL. Add one, then resend.")
        post.assert_not_called()
        self.assertEqual(self.state(), ("failed", 1))

    def test_6_command_resends_failed_and_pending_only(self):
        self.receive(self.make_line(), **self.answering(200))
        self.receive(self.make_line(), side_effect=self.unreachable)
        self.receive(self.make_line(), side_effect=self.unreachable)
        OutboundWebhook.objects.filter(pk=OutboundWebhook.objects.last().pk).update(status="pending", attempts=0)
        OutboundWebhook.objects.update(next_attempt_at=None)
        out = StringIO()
        with mock.patch("supplier_graph.webhooks.requests.post", **self.answering(200)) as post:
            call_command("retry_webhooks", stdout=out)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(out.getvalue().strip(), "Resent 2: 2 delivered, 0 still not delivered.")
        self.assertEqual(OutboundWebhook.objects.exclude(status="delivered").count(), 0)


class SupplierInfoLoginTests(TestCase):
    """Cases 1-4 of docs/slices/read_api_login_spec.md."""

    def setUp(self):
        line = make_order_line()
        supplier = line.purchase_order.supplier
        self.urls = ["/api/parts/TST-1/suppliers/", f"/api/suppliers/{supplier.pk}/certifications/"]

    def test_1_signed_out_gets_no_supplier_data(self):
        for url in self.urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 403, url)
            self.assertNotIn("Test Supplier", response.content.decode())

    def test_2_signed_out_cannot_tell_what_exists(self):
        for url in ["/api/parts/NOPE/suppliers/", "/api/suppliers/99999/certifications/"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_3_signed_in_session_can_read(self):
        sign_in(self.client)
        for url in self.urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_4_password_in_the_request_is_refused(self):
        User.objects.create_user("clerk", password="test-only-pass-123")
        header = "Basic " + base64.b64encode(b"clerk:test-only-pass-123").decode()
        for url in self.urls:
            self.assertEqual(self.client.get(url, headers={"Authorization": header}).status_code, 403, url)


class LoginTests(TestCase):
    """Cases 1-6 and 8 of docs/slices/require_login_spec.md."""

    url = "/api/receiving-events/"
    password = "test-only-pass-123"

    def setUp(self):
        self.line = make_order_line(10)
        self.user = User.objects.create_user("clerk", password=self.password)
        self.body = {"order_line": self.line.pk, "quantity": 4, "condition": "good"}

    def post(self, client, token=None, **extra):
        headers = {"X-CSRFToken": token} if token else {}
        return client.post(self.url, {**self.body, **extra}, content_type="application/json", headers=headers)

    def signed_in_client(self):
        """Signs in through the page, with CSRF checks on as a browser has them."""
        client = Client(enforce_csrf_checks=True)
        client.get("/login/")
        response = client.post(
            "/login/",
            {"username": "clerk", "password": self.password, "csrfmiddlewaretoken": client.cookies["csrftoken"].value},
        )
        self.assertRedirects(response, "/demo/", fetch_redirect_response=False)
        client.get("/demo/")
        return client, client.cookies["csrftoken"].value

    def test_1_signed_out_records_nothing(self):
        self.assertEqual(self.post(self.client).status_code, 403)
        self.assertEqual(ReceivingEvent.objects.count(), 0)

    def test_2_and_4_saved_with_the_signed_in_name(self):
        other = User.objects.create_user("someone-else")
        client, token = self.signed_in_client()
        response = self.post(client, token, received_by=other.pk)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(ReceivingEvent.objects.get().received_by, self.user)
        self.assertEqual(response.json()["receiving_event"]["received_by"], "clerk")

    def test_3_no_csrf_token_is_refused(self):
        client, _ = self.signed_in_client()
        self.assertEqual(self.post(client).status_code, 403)
        self.assertEqual(ReceivingEvent.objects.count(), 0)

    def test_5_what_needs_a_login(self):
        response = self.client.get("/demo/")
        self.assertRedirects(response, "/login/?next=/demo/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/api/demo/webhook-log/").status_code, 403)
        self.assertEqual(self.client.get("/api/demo/failed-webhooks/").status_code, 403)
        self.assertEqual(self.client.post("/api/demo/failed-webhooks/1/resend/").status_code, 403)
        supplier = self.line.purchase_order.supplier
        receiver = f"/api/demo/webhook-receiver/{supplier.pk}/"
        self.assertEqual(self.client.post(receiver, {}, content_type="application/json").status_code, 200)

    def test_6_wrong_password_and_sign_out(self):
        response = self.client.post("/login/", {"username": "clerk", "password": "wrong"})
        self.assertContains(response, "That user name and password do not match.")
        client, token = self.signed_in_client()
        response = client.post("/logout/", {"csrfmiddlewaretoken": token})
        self.assertRedirects(response, "/login/", fetch_redirect_response=False)
        self.assertEqual(client.get("/demo/").status_code, 302)

    def test_8_webhook_does_not_name_the_employee(self):
        supplier = self.line.purchase_order.supplier
        supplier.webhook_url = "http://supplier.invalid/hook"
        supplier.save()
        client, token = self.signed_in_client()
        with mock.patch("supplier_graph.views.dispatch_event", return_value="") as send:
            self.post(client, token)
        self.assertNotIn("clerk", json.dumps(send.call_args.args[1]))


NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)


@override_settings(WEBHOOK_SECRET=SECRET)
class AutoRetryTests(SignedIn, TestCase):
    """Spec: docs/slices/auto_retry_spec.md."""

    def make_record(self, age=timedelta(0), **fields):
        line = make_order_line_unique(10)
        supplier = line.purchase_order.supplier
        supplier.webhook_url = "http://supplier.invalid/hook"
        supplier.save()
        record = OutboundWebhook.objects.create(supplier=supplier, event_type="order_line.partial", data={"a": 1})
        OutboundWebhook.objects.filter(pk=record.pk).update(created_at=NOW - age, **fields)
        record.refresh_from_db()
        return record

    def answer(self, code, **headers):
        return {"return_value": mock.Mock(ok=code < 400, status_code=code, headers=headers)}

    def send(self, record, **post_behaviour):
        with (
            mock.patch("django.utils.timezone.now", return_value=NOW),
            mock.patch("supplier_graph.webhooks.requests.post", **post_behaviour) as post,
        ):
            result = send_outbound(record)
        record.refresh_from_db()
        return result, post

    def test_1_waits_grow(self):
        for before, wait in ((0, 30), (1, 120), (2, 600), (3, 3600), (9, 3600)):
            with self.subTest(attempt=before + 1):
                record = self.make_record(attempts=before)
                self.send(record, **self.answer(500))
                self.assertEqual((record.status, record.next_attempt_at), ("failed", NOW + timedelta(seconds=wait)))

    def test_2_pass_sends_only_what_is_due(self):
        due = self.make_record(status="failed", next_attempt_at=NOW)
        self.make_record(status="failed", next_attempt_at=NOW + timedelta(seconds=1))
        self.make_record(status="delivered")
        self.make_record(status="given_up")
        with (
            mock.patch("django.utils.timezone.now", return_value=NOW),
            mock.patch("supplier_graph.webhooks.requests.post", **self.answer(200)) as post,
        ):
            call_command("retry_webhooks", stdout=StringIO())
        self.assertEqual(post.call_count, 1)
        due.refresh_from_db()
        self.assertEqual(due.status, "delivered")

    def test_3_second_claim_loses(self):
        record = self.make_record()
        other = OutboundWebhook.objects.get(pk=record.pk)
        self.assertTrue(claim(record))
        self.assertFalse(claim(other))
        result, post = self.send(other)
        self.assertIsNone(result)
        post.assert_not_called()

    def test_5_claim_expires_after_60_seconds(self):
        fresh = self.make_record(status="sending", claimed_at=NOW - timedelta(seconds=59))
        stale = self.make_record(status="sending", claimed_at=NOW - timedelta(seconds=60))
        with mock.patch("django.utils.timezone.now", return_value=NOW):
            self.assertEqual((claim(fresh), claim(stale)), (False, True))

    def test_6_hopeless_or_old_is_given_up(self):
        for code in (400, 401, 403, 404, 410):
            with self.subTest(code=code):
                record = self.make_record()
                self.send(record, **self.answer(code))
                self.assertEqual((record.status, record.next_attempt_at), ("given_up", None))
        old = self.make_record(age=timedelta(hours=24))
        self.send(old, **self.answer(500))
        self.assertEqual(old.status, "given_up")
        young = self.make_record(age=timedelta(hours=23))
        self.send(young, **self.answer(500))
        self.assertEqual(young.status, "failed")

    def test_7_retry_after_when_longer(self):
        for header, wait in (("300", 300), ("5", 30), ("soon", 30)):
            with self.subTest(header=header):
                record = self.make_record()
                self.send(record, **self.answer(429, **{"Retry-After": header}))
                self.assertEqual(record.next_attempt_at, NOW + timedelta(seconds=wait))

    def test_8_resend_ignores_the_schedule_but_not_a_claim(self):
        for state in ("failed", "given_up"):
            record = self.make_record(status=state, next_attempt_at=NOW + timedelta(days=999))
            with mock.patch("supplier_graph.webhooks.requests.post", **self.answer(200)):
                response = self.client.post(f"/api/demo/failed-webhooks/{record.pk}/resend/")
            self.assertTrue(response.json()["delivered"], state)
        busy = self.make_record(status="sending", claimed_at=timezone.now())
        with mock.patch("supplier_graph.webhooks.requests.post") as post:
            response = self.client.post(f"/api/demo/failed-webhooks/{busy.pk}/resend/")
        self.assertEqual(
            response.json(), {"delivered": False, "busy": True, "error": "This one is already being sent."}
        )
        post.assert_not_called()

    def test_9_list_gives_state_and_next_try(self):
        self.make_record(status="given_up")
        (item,) = self.client.get("/api/demo/failed-webhooks/").json()
        self.assertEqual((item["state"], item["next_attempt_at"]), ("given_up", None))

    def test_10_watch_waits_after_each_pass_and_survives_an_error(self):
        _, second = self.make_record(), self.make_record()
        events = []

        def post(*args, **kwargs):
            events.append("send")
            if len(events) == 1:
                raise RuntimeError("boom")
            return mock.Mock(ok=True, status_code=200)

        def sleep(seconds):
            events.append(seconds)
            if events.count(seconds) == 2:
                raise KeyboardInterrupt

        with (
            mock.patch("supplier_graph.webhooks.requests.post", side_effect=post),
            mock.patch("time.sleep", side_effect=sleep),
            self.assertLogs("supplier_graph", level="ERROR"),
        ):
            call_command("retry_webhooks", "--watch", stdout=StringIO())
        self.assertEqual(events, ["send", "send", 30, 30])
        second.refresh_from_db()
        self.assertEqual(second.status, "delivered")


class OrderStatusTests(SignedIn, APITestCase):
    """Cases 1-7 of docs/slices/order_status_spec.md."""

    def setUp(self):
        super().setUp()
        supplier = Supplier.objects.create(name="Test Supplier")
        self.order = PurchaseOrder.objects.create(supplier=supplier, po_number="PO-TEST-1")
        self.lines = []
        for number in (1, 2, 3):
            part = Part.objects.create(sku=f"TST-{number}", name="Test part")
            supplier_part = SupplierPart.objects.create(supplier=supplier, part=part, lead_time_days=5)
            self.lines.append(
                OrderLine.objects.create(
                    purchase_order=self.order, supplier_part=supplier_part, quantity_ordered=500
                )
            )

    def receive(self, line, quantity, condition="good"):
        response = self.client.post(
            "/api/receiving-events/",
            {"order_line": line.pk, "quantity": quantity, "condition": condition},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        return response

    def order_status(self):
        self.order.refresh_from_db()
        return self.order.status

    def test_1_part_of_a_line(self):
        self.assertEqual(self.order_status(), "open")
        self.receive(self.lines[0], 200)
        self.assertEqual(self.order_status(), "partial")

    def test_2_last_line_completes_the_order(self):
        self.receive(self.lines[0], 500)
        self.receive(self.lines[1], 500)
        self.receive(self.lines[2], 499)
        self.assertEqual(self.order_status(), "partial")
        self.receive(self.lines[2], 1)
        self.assertEqual(self.order_status(), "received")

    def test_3_flagged_line_with_all_its_units_does_not_hold_the_order(self):
        for line in self.lines:
            self.receive(line, 500)
        self.receive(self.lines[2], 200, "damaged")
        self.lines[2].refresh_from_db()
        self.assertEqual(self.lines[2].status, OrderLine.Status.FLAGGED)
        self.assertEqual(self.order_status(), "received")

    def test_4_damaged_delivery_alone(self):
        self.receive(self.lines[0], 500, "damaged")
        self.assertEqual(self.order_status(), "open")

    def test_5_closed_and_cancelled_are_left_alone(self):
        for status in ("closed", "cancelled"):
            with self.subTest(status=status):
                PurchaseOrder.objects.filter(pk=self.order.pk).update(status=status)
                response = self.receive(self.lines[0], 100)
                self.assertEqual(self.order_status(), status)
                self.assertEqual(response.data["purchase_order"]["status"], status)

    def test_6_response_states_the_order_status(self):
        response = self.receive(self.lines[0], 200)
        self.assertEqual(
            response.data["purchase_order"],
            {"po_number": "PO-TEST-1", "status": "partial", "status_display": "Partially received"},
        )

    def test_7_command_corrects_existing_orders(self):
        OrderLine.objects.filter(purchase_order=self.order).update(quantity_received=500)
        out = StringIO()
        call_command("update_order_statuses", stdout=out)
        self.assertEqual(self.order_status(), "received")
        self.assertEqual(out.getvalue().strip(), "Updated 1 purchase order(s).")

        out = StringIO()
        call_command("update_order_statuses", stdout=out)
        self.assertEqual(out.getvalue().strip(), "Updated 0 purchase order(s).")


class DeliveryHistoryTests(SignedIn, APITestCase):
    """Cases 1-4 of docs/slices/delivery_history_spec.md."""

    def setUp(self):
        super().setUp()
        self.line = make_order_line(1000)

    def url(self, pk):
        return f"/api/demo/order-lines/{pk}/deliveries/"

    def receive(self, quantity, condition="good", note=""):
        response = self.client.post(
            "/api/receiving-events/",
            {"order_line": self.line.pk, "quantity": quantity, "condition": condition, "supplier_note": note},
            format="json",
        )
        self.assertEqual(response.status_code, 201)

    def test_1_newest_first_with_every_field(self):
        self.receive(200, "damaged", "Crushed box")
        self.receive(500)
        self.receive(300)
        other = OrderLine.objects.create(
            purchase_order=self.line.purchase_order, supplier_part=self.line.supplier_part, quantity_ordered=5
        )
        ReceivingEvent.objects.create(order_line=other, quantity=1)

        deliveries = self.client.get(self.url(self.line.pk)).json()["deliveries"]

        self.assertEqual([d["quantity"] for d in deliveries], [300, 500, 200])
        first = deliveries[-1]
        self.assertEqual(
            (first["condition"], first["condition_display"], first["supplier_note"], first["received_by"]),
            ("damaged", "Damaged", "Crushed box", "clerk"),
        )
        self.assertTrue(first["received_at"])

    def test_2_a_delivery_from_before_logins_has_no_name(self):
        ReceivingEvent.objects.create(order_line=self.line, quantity=1)
        deliveries = self.client.get(self.url(self.line.pk)).json()["deliveries"]
        self.assertIsNone(deliveries[0]["received_by"])

    def test_3_no_deliveries_and_unknown_line(self):
        self.assertEqual(self.client.get(self.url(self.line.pk)).json()["deliveries"], [])
        self.assertEqual(self.client.get(self.url(self.line.pk + 999)).status_code, 404)

    def test_4_needs_a_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url(self.line.pk)).status_code, 403)


class DoubleSubmitTests(SignedIn, APITestCase):
    """Cases 1-5 of docs/slices/double_submit_spec.md."""

    A = "11111111-1111-4111-8111-111111111111"
    B = "22222222-2222-4222-8222-222222222222"

    def setUp(self):
        super().setUp()
        self.line = make_order_line(500)
        Supplier.objects.update(webhook_url="http://127.0.0.1:9/hook/")
        patcher = mock.patch("supplier_graph.views.dispatch_event", return_value="")
        self.dispatch = patcher.start()
        self.addCleanup(patcher.stop)

    def send(self, submission_id=None, quantity=200):
        body = {"order_line": self.line.pk, "quantity": quantity, "condition": "good"}
        if submission_id:
            body["submission_id"] = submission_id
        return self.client.post("/api/receiving-events/", body, format="json")

    def assert_recorded(self, units, entries):
        self.line.refresh_from_db()
        self.assertEqual(self.line.quantity_received, units)
        self.assertEqual(ReceivingEvent.objects.count(), entries)
        self.assertEqual(OutboundWebhook.objects.count(), entries)
        self.assertEqual(self.dispatch.call_count, entries)

    def test_1_a_repeat_changes_nothing(self):
        first = self.send(self.A)
        again = self.send(self.A)
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertTrue(again.data["duplicate"])
        self.assertEqual(again.data["receiving_event"]["id"], first.data["receiving_event"]["id"])
        self.assertEqual(again.data["order_line"]["quantity_received"], 200)
        self.assertEqual(again.data["purchase_order"]["status"], "partial")
        self.assert_recorded(200, 1)

    def test_2_a_new_id_is_a_new_delivery(self):
        self.send(self.A)
        self.assertEqual(self.send(self.B).status_code, 201)
        self.assert_recorded(400, 2)

    def test_3_without_an_id_each_is_counted(self):
        self.send()
        self.assertEqual(self.send().status_code, 201)
        self.assert_recorded(400, 2)

    def test_4_an_id_reused_for_other_details_is_refused(self):
        self.send(self.A)
        response = self.send(self.A, quantity=100)
        self.assertEqual(response.status_code, 400)
        self.assertIn("submission_id", response.data)
        self.assert_recorded(200, 1)

    def test_5_the_id_must_be_a_uuid(self):
        self.assertEqual(self.send("twice").status_code, 400)
        self.assert_recorded(0, 0)

    def test_1_the_repeat_answers_with_its_own_delivery(self):
        self.send(self.A, quantity=100)
        second = self.send(self.B)
        again = self.send(self.B)
        self.assertEqual(again.data["receiving_event"]["id"], second.data["receiving_event"]["id"])

    def test_3_other_database_errors_are_not_taken_for_repeats(self):
        self.send()
        with mock.patch("supplier_graph.views.update_order_status", side_effect=IntegrityError("other")):
            with self.assertRaises(IntegrityError):
                self.send()


class CorrectDeliveryTests(SignedIn, APITestCase):
    """Cases 1-11 of docs/slices/correct_delivery_spec.md."""

    def setUp(self):
        super().setUp()
        self.line = make_order_line(500)
        Supplier.objects.update(webhook_url="http://127.0.0.1:9/hook/")
        patcher = mock.patch("supplier_graph.views.dispatch_event", return_value="")
        self.dispatch = patcher.start()
        self.addCleanup(patcher.stop)

    def receive(self, quantity, condition="good", **extra):
        response = self.client.post(
            "/api/receiving-events/",
            {"order_line": self.line.pk, "quantity": quantity, "condition": condition, **extra},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        return response.data["receiving_event"]["id"]

    def cancel(self, pk, reason="Counted the wrong pallet"):
        return self.client.post(f"/api/receiving-events/{pk}/cancel/", {"reason": reason}, format="json")

    def state(self):
        self.line.refresh_from_db()
        order = PurchaseOrder.objects.get(pk=self.line.purchase_order_id)
        return (self.line.quantity_received, self.line.status, order.status)

    def test_1_line_and_order_are_worked_out_again(self):
        self.receive(200)
        second = self.receive(300)
        self.assertEqual(self.state(), (500, "received", "received"))
        response = self.cancel(second)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.state(), (200, "partial", "partial"))
        self.assertEqual(response.data["order_line"]["quantity_received"], 200)
        self.assertEqual(response.data["order_line"]["status"], "partial")
        self.assertEqual(response.data["purchase_order"]["status"], "partial")
        self.assertEqual(ReceivingEvent.objects.get(pk=second).quantity, 300)

    def check_example(self, deliveries, cancelled, expected):
        ids = [self.receive(quantity, condition) for quantity, condition in deliveries]
        for index in cancelled:
            self.assertEqual(self.cancel(ids[index]).status_code, 200)
        self.assertEqual(self.state(), expected)

    def test_2_example_b_both_cancelled(self):
        self.check_example([(200, "good"), (300, "good")], [1, 0], (0, "pending", "open"))

    def test_2_example_c_damaged_cancelled(self):
        self.check_example([(500, "good"), (200, "damaged")], [1], (500, "received", "received"))

    def test_2_example_d_earlier_damage_flags_again(self):
        self.check_example([(200, "good"), (50, "damaged"), (300, "good")], [2], (200, "flagged", "partial"))

    def test_2_example_e_only_damage_left(self):
        self.check_example([(200, "good"), (50, "damaged")], [0], (0, "flagged", "open"))

    def test_2_units_with_no_delivery_behind_them_are_kept(self):
        OrderLine.objects.filter(pk=self.line.pk).update(quantity_received=100)
        self.check_example([(200, "good")], [0], (100, "partial", "partial"))

    def test_2_a_line_lowered_in_admin_does_not_go_below_zero(self):
        pk = self.receive(200)
        OrderLine.objects.filter(pk=self.line.pk).update(quantity_received=50)
        self.assertEqual(self.cancel(pk).status_code, 200)
        self.assertEqual(self.state()[:2], (0, "pending"))

    def test_3_reason_who_and_when_are_kept(self):
        first = self.receive(200)
        second = self.receive(300)
        self.cancel(second, "  Typed 300 for 30  ")
        deliveries = self.client.get(f"/api/demo/order-lines/{self.line.pk}/deliveries/").json()["deliveries"]
        self.assertEqual([d["id"] for d in deliveries], [second, first])
        cancellation = deliveries[0]["cancellation"]
        self.assertEqual((cancellation["reason"], cancellation["cancelled_by"]), ("Typed 300 for 30", "clerk"))
        self.assertTrue(cancellation["cancelled_at"])
        self.assertIsNone(deliveries[1]["cancellation"])

    def test_4_only_once(self):
        self.receive(200)
        second = self.receive(100)
        self.cancel(second)
        sent = self.dispatch.call_count
        response = self.cancel(second)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["detail"], "This delivery is already cancelled.")
        self.assertEqual(self.state()[0], 200)
        self.assertEqual(self.dispatch.call_count, sent)
        self.assertEqual(self.cancel(second + 999).status_code, 404)

    def test_5_a_reason_is_required(self):
        pk = self.receive(200)
        for body in ({}, {"reason": "   "}, {"reason": "x" * 501}):
            with self.subTest(body=body):
                response = self.client.post(f"/api/receiving-events/{pk}/cancel/", body, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("reason", response.data)
        self.assertEqual(self.state()[0], 200)

    def test_6_needs_a_login(self):
        pk = self.receive(200)
        self.client.logout()
        self.assertEqual(self.cancel(pk).status_code, 403)
        self.assertEqual(self.state()[0], 200)

    def test_7_the_supplier_is_told(self):
        self.receive(200)
        second = self.receive(300, supplier_note="Left at dock")
        self.dispatch.reset_mock()
        self.cancel(second, "private remark")
        self.dispatch.assert_called_once()
        event_type, data = self.dispatch.call_args.args
        self.assertEqual(event_type, "order_line.corrected")
        self.assertEqual(
            data,
            {
                "order_line_id": self.line.pk,
                "purchase_order": "PO-TEST-1",
                "sku": "TST-1",
                "quantity_ordered": 500,
                "quantity_received": 200,
                "quantity_over": 0,
                "status": "partial",
                "receiving_event_id": second,
                "condition": "good",
                "cancellation_id": DeliveryCancellation.objects.get().pk,
                "cancelled_quantity": 300,
            },
        )
        record = OutboundWebhook.objects.get(event_type="order_line.corrected")
        self.assertEqual((record.data, record.status), (data, "delivered"))

    def test_7_no_url_no_webhook(self):
        Supplier.objects.update(webhook_url="")
        pk = self.receive(200)
        self.assertEqual(self.cancel(pk).status_code, 200)
        self.assertFalse(OutboundWebhook.objects.exists())

    def test_8_a_closed_order_stays_closed(self):
        pk = self.receive(200)
        for status in ("closed", "cancelled"):
            with self.subTest(status=status):
                PurchaseOrder.objects.update(status=status)
                if status == "cancelled":
                    pk = self.receive(10)
                self.cancel(pk)
                self.assertEqual(self.state()[2], status)

    def test_9_a_repeat_says_it_was_cancelled(self):
        key = "33333333-3333-4333-8333-333333333333"
        pk = self.receive(200, submission_id=key)
        body = {"order_line": self.line.pk, "quantity": 200, "condition": "good", "submission_id": key}
        before = self.client.post("/api/receiving-events/", body, format="json")
        self.assertNotIn("cancelled", before.data)
        self.cancel(pk)
        again = self.client.post("/api/receiving-events/", body, format="json")
        self.assertEqual((again.status_code, again.data["duplicate"], again.data["cancelled"]), (200, True, True))
        self.assertEqual(ReceivingEvent.objects.count(), 1)
        self.assertEqual(self.state()[0], 0)

    def test_10_all_or_nothing(self):
        pk = self.receive(200)
        with mock.patch("supplier_graph.views.update_order_status", side_effect=IntegrityError("other")):
            with self.assertRaises(IntegrityError):
                self.cancel(pk)
        self.assertEqual(self.state()[:2], (200, "partial"))
        self.assertEqual(self.cancel(pk).status_code, 200)

    def test_11_admin_cannot_delete_a_delivery(self):
        pk = self.receive(200)
        User.objects.filter(username="clerk").update(is_staff=True, is_superuser=True)
        response = self.client.post(f"/admin/supplier_graph/receivingevent/{pk}/delete/", {"post": "yes"})
        self.assertEqual(response.status_code, 403)
        self.client.post(
            "/admin/supplier_graph/receivingevent/",
            {"action": "delete_selected", "_selected_action": [pk], "post": "yes"},
        )
        self.assertTrue(ReceivingEvent.objects.filter(pk=pk).exists())


class RestoreDeliveryTests(SignedIn, APITestCase):
    """Cases 1-7 of docs/slices/restore_delivery_spec.md."""

    receive = CorrectDeliveryTests.receive
    cancel = CorrectDeliveryTests.cancel
    state = CorrectDeliveryTests.state

    def setUp(self):
        super().setUp()
        self.line = make_order_line(500)
        Supplier.objects.update(webhook_url="http://127.0.0.1:9/hook/")
        patcher = mock.patch("supplier_graph.views.dispatch_event", return_value="")
        self.dispatch = patcher.start()
        self.addCleanup(patcher.stop)
        User.objects.filter(username="clerk").update(is_staff=True)

    def restore(self, pk):
        return self.client.post(f"/api/receiving-events/{pk}/restore/", {}, format="json")

    def test_restore_1_line_and_order_are_worked_out_again(self):
        self.receive(200)
        second = self.receive(300)
        self.cancel(second)
        self.assertEqual(self.state(), (200, "partial", "partial"))
        response = self.restore(second)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.state(), (500, "received", "received"))
        self.assertEqual(response.data["order_line"]["quantity_received"], 500)
        self.assertEqual(response.data["purchase_order"]["status"], "received")

    def test_restore_2_damage_flags_the_line_again(self):
        self.receive(200)
        damaged = self.receive(50, "damaged")
        self.cancel(damaged)
        self.assertEqual(self.state()[:2], (200, "partial"))
        self.restore(damaged)
        self.assertEqual(self.state()[:2], (200, "flagged"))

    def test_restore_3_every_cancel_and_restore_is_kept(self):
        pk = self.receive(300)
        self.cancel(pk, "First mistake")
        self.restore(pk)
        self.assertEqual(self.cancel(pk, "Second time").status_code, 200)
        url = f"/api/demo/order-lines/{self.line.pk}/deliveries/"
        data = self.client.get(url).json()
        delivery = data["deliveries"][0]
        first, second = delivery["cancellations"]
        self.assertEqual(
            (first["reason"], first["cancelled_by"], first["restored_by"]), ("First mistake", "clerk", "clerk")
        )
        self.assertTrue(first["restored_at"])
        self.assertEqual((second["reason"], second["restored_by"], second["restored_at"]), ("Second time", None, None))
        self.assertEqual(delivery["cancellation"], second)
        self.assertTrue(data["can_restore"])
        self.restore(pk)
        self.assertIsNone(self.client.get(url).json()["deliveries"][0]["cancellation"])
        self.assertEqual(self.state()[0], 300)

    def test_restore_4_supervisors_only(self):
        pk = self.receive(200)
        self.cancel(pk)
        User.objects.filter(username="clerk").update(is_staff=False)
        response = self.restore(pk)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["detail"], "Only a supervisor can restore a cancelled delivery.")
        url = f"/api/demo/order-lines/{self.line.pk}/deliveries/"
        self.assertFalse(self.client.get(url).json()["can_restore"])
        self.client.logout()
        self.assertEqual(self.restore(pk).status_code, 403)
        self.assertEqual(self.state()[0], 0)

    def test_restore_5_only_what_is_cancelled(self):
        pk = self.receive(200)
        self.assertEqual(self.restore(pk).status_code, 409)
        self.cancel(pk)
        self.restore(pk)
        self.assertEqual(self.restore(pk).status_code, 409)
        self.assertEqual(self.state()[0], 200)
        self.assertEqual(self.restore(pk + 999).status_code, 404)

    def test_restore_5_two_restores_at_once_count_the_units_once(self):
        pk = self.receive(200)
        self.cancel(pk)
        interfered = []

        def restore_elsewhere_first(execute, sql, params, many, context):
            # Lands after this request has read the cancellation and before it writes.
            if sql.startswith('UPDATE "supplier_graph_deliverycancellation"') and not interfered:
                interfered.append(True)
                DeliveryCancellation.objects.update(restored_at=timezone.now())
            return execute(sql, params, many, context)

        with connection.execute_wrapper(restore_elsewhere_first):
            self.assertEqual(self.restore(pk).status_code, 409)
        self.assertTrue(interfered)
        self.assertEqual(self.state()[0], 0)

    def test_restore_6_the_supplier_is_told(self):
        pk = self.receive(200)
        self.cancel(pk)
        self.dispatch.reset_mock()
        self.restore(pk)
        self.dispatch.assert_called_once()
        event_type, data = self.dispatch.call_args.args
        self.assertEqual(event_type, "order_line.corrected")
        self.assertEqual(
            (data["restored_quantity"], data["quantity_received"], data["receiving_event_id"]), (200, 200, pk)
        )
        self.assertEqual(data["cancellation_id"], DeliveryCancellation.objects.get().pk)
        self.assertNotIn("cancelled_quantity", data)
        self.assertNotIn("clerk", json.dumps(data))
        self.assertNotIn("wrong pallet", json.dumps(data))

    def test_restore_7_a_restored_delivery_repeats_as_usual(self):
        key = "33333333-3333-4333-8333-333333333333"
        pk = self.receive(200, submission_id=key)
        self.cancel(pk)
        self.restore(pk)
        again = self.client.post(
            "/api/receiving-events/",
            {"order_line": self.line.pk, "quantity": 200, "condition": "good", "submission_id": key},
            format="json",
        )
        self.assertTrue(again.data["duplicate"])
        self.assertNotIn("cancelled", again.data)


class OwnCancelTests(SignedIn, APITestCase):
    """Cases 1-5 of docs/slices/own_cancel_spec.md. "clerk" is an ordinary employee."""

    receive = CorrectDeliveryTests.receive
    cancel = CorrectDeliveryTests.cancel
    state = CorrectDeliveryTests.state

    def setUp(self):
        super().setUp()
        self.line = make_order_line(500)
        Supplier.objects.update(webhook_url="http://127.0.0.1:9/hook/")
        patcher = mock.patch("supplier_graph.views.dispatch_event", return_value="")
        self.dispatch = patcher.start()
        self.addCleanup(patcher.stop)

    def sign_in_as(self, username, is_staff=False):
        self.client.force_login(User.objects.get_or_create(username=username, defaults={"is_staff": is_staff})[0])

    def history(self):
        deliveries = self.client.get(f"/api/demo/order-lines/{self.line.pk}/deliveries/").json()["deliveries"]
        return {d["id"]: d["can_cancel"] for d in deliveries}

    def test_own_1_your_own(self):
        pk = self.receive(200)
        self.assertEqual(self.cancel(pk).status_code, 200)

    def test_own_2_not_someone_elses(self):
        pk = self.receive(200)
        self.sign_in_as("sam")
        self.dispatch.reset_mock()
        response = self.cancel(pk)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.data,
            {"detail": "Only the person who recorded this delivery, or a supervisor, can cancel it.", "code": "not_yours"},
        )
        self.assertEqual(self.state()[0], 200)
        self.assertFalse(DeliveryCancellation.objects.exists())
        self.dispatch.assert_not_called()

    def test_own_3_a_supervisor_can_cancel_anyones(self):
        pk = self.receive(200)
        self.sign_in_as("jordan", is_staff=True)
        self.assertEqual(self.cancel(pk).status_code, 200)

    def test_own_4_no_recorder_means_supervisor_only(self):
        OrderLine.objects.filter(pk=self.line.pk).update(quantity_received=10)
        pk = ReceivingEvent.objects.create(order_line=self.line, quantity=10).pk
        self.assertEqual(self.cancel(pk).status_code, 403)
        self.sign_in_as("jordan", is_staff=True)
        self.assertEqual(self.cancel(pk).status_code, 200)

    def test_own_5_history_says_who_may(self):
        mine = self.receive(200)
        nobodys = ReceivingEvent.objects.create(order_line=self.line, quantity=1).pk
        self.sign_in_as("sam")
        theirs = self.receive(100)
        self.assertEqual(self.history(), {mine: False, nobodys: False, theirs: True})
        self.sign_in_as("jordan", is_staff=True)
        self.assertEqual(self.history(), {mine: True, nobodys: True, theirs: True})


# A quick hasher: these tests check many passwords, and none is about hashing.
@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SignInLimitTests(TestCase):
    """Cases 1-10 of docs/slices/sign_in_limit_spec.md."""

    password = "test-only-pass-123"
    start = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    locked_message = "Too many wrong passwords for this user name."

    def setUp(self):
        User.objects.create_user("clerk", password=self.password)
        clock = mock.patch("django.utils.timezone.now", return_value=self.start)
        self.now = clock.start()
        self.addCleanup(clock.stop)

    def sign_in(self, password=None, username="clerk", url="/login/"):
        """A fresh browser each time; returns the response."""
        return Client().post(url, {"username": username, "password": password or self.password})

    def wrong(self, times, **kwargs):
        for _ in range(times):
            response = self.sign_in("not-it", **kwargs)
        return response

    def assert_signed_in(self, response):
        self.assertEqual(response.status_code, 302)

    def assert_locked(self, response):
        self.assertContains(response, self.locked_message)

    def test_limit_1_four_wrong_then_right(self):
        self.assertNotContains(self.wrong(4), self.locked_message)
        self.assert_signed_in(self.sign_in())
        self.wrong(4)
        self.assert_signed_in(self.sign_in())

    def test_limit_2_five_wrong_locks(self):
        response = self.wrong(5)
        self.assert_locked(response)
        self.assertContains(response, "Wait 15 minutes")
        self.assert_locked(self.sign_in())

    def test_limit_3_ends_after_15_minutes(self):
        self.wrong(5)
        self.now.return_value = self.start + timedelta(minutes=10)
        self.wrong(3)
        self.now.return_value = self.start + timedelta(minutes=14, seconds=59)
        self.assert_locked(self.sign_in())
        self.now.return_value = self.start + timedelta(minutes=15)
        self.assert_signed_in(self.sign_in())

    def test_limit_3_after_the_lock_there_are_five_tries_again(self):
        self.wrong(5)
        self.now.return_value = self.start + timedelta(minutes=15)
        self.assertNotContains(self.wrong(4), self.locked_message)
        self.assert_signed_in(self.sign_in())

    def test_limit_4_others_are_unaffected(self):
        User.objects.create_user("sam", password=self.password)
        signed_in = Client()
        signed_in.post("/login/", {"username": "clerk", "password": self.password})
        self.wrong(5)
        self.assert_signed_in(self.sign_in(username="sam"))
        self.assertEqual(signed_in.get("/demo/").status_code, 200)

    def test_limit_5_a_name_with_no_account_looks_the_same(self):
        self.assert_locked(self.wrong(5, username="nobody"))

    def test_limit_6_capitals_give_no_extra_tries(self):
        self.wrong(3, username="Clerk")
        self.wrong(2, username="CLERK")
        self.assert_locked(self.sign_in())

    def test_limit_7_admin_shares_the_count(self):
        User.objects.filter(username="clerk").update(is_staff=True)
        self.wrong(3)
        self.assert_locked(self.wrong(2, url="/admin/login/"))
        self.assert_locked(self.sign_in(url="/admin/login/"))

    def test_limit_8_counted_before_the_password_is_checked(self):
        self.wrong(4)
        real = ModelBackend.authenticate
        meanwhile = []

        def check(backend, request, username=None, password=None, **kwargs):
            if not meanwhile:
                # A sixth try arriving while the fifth is still being checked.
                meanwhile.append(None)
                meanwhile[0] = authenticate(username="clerk", password=self.password)
            return real(backend, request, username=username, password=password, **kwargs)

        with mock.patch.object(ModelBackend, "authenticate", check):
            self.assertIsNotNone(authenticate(username="clerk", password=self.password))
        self.assertEqual(meanwhile, [None])

    def test_limit_9_an_administrator_can_unlock(self):
        self.wrong(5)
        admin = Client()
        admin.force_login(User.objects.create_superuser("boss", password=self.password))
        record = SignInAttempts.objects.get(username="clerk")
        self.assertContains(admin.get("/admin/supplier_graph/signinattempts/"), "clerk")
        admin.post(f"/admin/supplier_graph/signinattempts/{record.pk}/delete/", {"post": "yes"})
        self.assert_signed_in(self.sign_in())

    def test_limit_10_the_receiver_ignores_passwords(self):
        supplier = Supplier.objects.create(name="Test Supplier")
        header = "Basic " + base64.b64encode(b"clerk:not-it").decode()
        for _ in range(6):
            response = Client().post(
                f"/api/demo/webhook-receiver/{supplier.pk}/",
                {"event_type": "x"},
                content_type="application/json",
                headers={"Authorization": header},
            )
            self.assertEqual(response.status_code, 200)
        self.assert_signed_in(self.sign_in())


class SupplierWarningTests(SignedIn, TestCase):
    """Cases 1-5 of docs/slices/supplier_warning_spec.md."""

    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)

    def setUp(self):
        super().setUp()
        clock = mock.patch("django.utils.timezone.now", return_value=self.now)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def record(self, name, state, age=timedelta(hours=1), claimed=None):
        supplier, _ = Supplier.objects.get_or_create(name=name, defaults={"webhook_url": "http://supplier.invalid/h"})
        record = OutboundWebhook.objects.create(supplier=supplier, event_type="order_line.partial", data={})
        OutboundWebhook.objects.filter(pk=record.pk).update(
            status=state, created_at=self.now - age, claimed_at=None if claimed is None else self.now - claimed
        )

    def warning(self):
        return self.client.get("/api/demo/delivery-warning/").json()

    def test_warning_1_counts_what_did_not_arrive(self):
        self.assertEqual(self.warning(), {"given_up": 0, "waiting": 0, "suppliers": [], "retrying": False})
        self.record("Titan", "given_up")
        self.record("Acme", "failed")
        self.record("Acme", "failed")
        self.record("Zed", "delivered")
        self.assertEqual(
            self.warning(), {"given_up": 1, "waiting": 2, "suppliers": ["Acme", "Titan"], "retrying": False}
        )

    def test_warning_2_unsent_and_interrupted(self):
        self.record("Fresh", "pending", age=timedelta(seconds=59))
        self.record("Busy", "sending", claimed=timedelta(seconds=59))
        self.assertEqual(self.warning()["waiting"], 0)
        self.record("Never", "pending", age=timedelta(seconds=60))
        self.record("Stopped", "sending", claimed=timedelta(seconds=60))
        self.assertEqual((self.warning()["waiting"], self.warning()["suppliers"]), (2, ["Never", "Stopped"]))

    def test_warning_3_running_for_two_minutes_after_a_sign_of_life(self):
        call_command("retry_webhooks", stdout=StringIO())
        self.assertFalse(self.warning()["retrying"])
        with mock.patch("time.sleep", side_effect=KeyboardInterrupt):
            call_command("retry_webhooks", "--watch", stdout=StringIO())
        self.clock.return_value = self.now + timedelta(seconds=119)
        self.assertTrue(self.warning()["retrying"])
        self.clock.return_value = self.now + timedelta(seconds=120)
        self.assertFalse(self.warning()["retrying"])

    def test_warning_4_a_slow_pass_still_counts(self):
        self.record("Acme", "failed")
        self.record("Acme", "failed")
        seen = []

        def slow(record, **kwargs):
            seen.append(RetryHeartbeat.objects.get().seen_at)
            self.clock.return_value += timedelta(seconds=100)
            return ""

        with (
            mock.patch("supplier_graph.management.commands.retry_webhooks.send_outbound", side_effect=slow),
            mock.patch("time.sleep", side_effect=KeyboardInterrupt),
        ):
            call_command("retry_webhooks", "--watch", stdout=StringIO())
        self.assertEqual(seen, [self.now, self.now + timedelta(seconds=100)])

    def test_warning_5_needs_a_login(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/demo/delivery-warning/").status_code, 403)


@override_settings(WEBHOOK_SECRET=SECRET)
class AuditSendTests(SignedIn, TestCase):
    """Spec: docs/slices/audit_fixes_spec.md, cases 1 to 3."""

    make_record = AutoRetryTests.make_record
    answer = AutoRetryTests.answer
    send = AutoRetryTests.send

    def test_audit_1_huge_retry_after_waits_a_day(self):
        for header in ("1000000000", "99999999999999999999"):
            with self.subTest(header=header):
                record = self.make_record()
                self.send(record, **self.answer(503, **{"Retry-After": header}))
                self.assertEqual(
                    (record.status, record.attempts, record.next_attempt_at),
                    ("failed", 1, NOW + timedelta(seconds=86400)),
                )

    def test_audit_2_unreadable_retry_after_is_ignored(self):
        for header in ("\u00b2", "9" * 5000, "-5", "Wed, 21 Oct 2026 07:28:00 GMT"):
            with self.subTest(header=header[:10]):
                record = self.make_record()
                self.send(record, **self.answer(503, **{"Retry-After": header}))
                self.assertEqual(
                    (record.status, record.next_attempt_at), ("failed", NOW + timedelta(seconds=30))
                )

    def test_audit_3_redirect_is_not_followed_or_delivered(self):
        for code in (301, 302, 303, 307, 308):
            with self.subTest(code=code):
                record = self.make_record()
                result, post = self.send(record, **self.answer(code))
                self.assertIs(post.call_args.kwargs["allow_redirects"], False)
                self.assertEqual(
                    result,
                    f"The supplier's system redirected to another address (error {code}). "
                    "Check its webhook URL.",
                )
                self.assertEqual(
                    (record.status, record.next_attempt_at), ("failed", NOW + timedelta(seconds=30))
                )


class AuditQuantityTests(SignedIn, APITestCase):
    """Spec: docs/slices/audit_fixes_spec.md, cases 4 and 5."""

    def receive(self, line, quantity):
        with mock.patch("supplier_graph.views.dispatch_event", return_value=""):
            return self.client.post(
                "/api/receiving-events/", {"order_line": line.pk, "quantity": quantity}, format="json"
            )

    def test_audit_4_largest_quantity_is_recorded(self):
        line = make_order_line(10)
        self.assertEqual(self.receive(line, 1_000_000).status_code, 201)
        line.refresh_from_db()
        self.assertEqual(line.quantity_received, 1_000_000)

    def test_audit_5_more_is_refused(self):
        line = make_order_line(10)
        response = self.receive(line, 1_000_001)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["quantity"], ["Enter 1,000,000 units or fewer for one delivery."])
        line.refresh_from_db()
        self.assertEqual((line.quantity_received, ReceivingEvent.objects.count()), (0, 0))
