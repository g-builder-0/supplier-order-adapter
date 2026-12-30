"""
Phase 6: the demo UI's own views. Deliberately kept separate from
views.py -- these aren't part of the real API surface (receiving events,
knowledge-graph queries); they exist to make Phase 3's webhook dispatcher
observable on camera, by having this same service also play the role of
an external subscriber receiving its own webhook.
"""

import hmac
from collections import Counter

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.views.generic import TemplateView
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    OrderLine,
    OutboundWebhook,
    Supplier,
    SupplierPart,
    WebhookDeliveryLog,
)
from .serializers import WebhookDeliveryLogSerializer
from .webhooks import (
    generate_signature,
    send_outbound,
    supplier_secret,
    undelivered_summary,
)


class DeskAPIView(APIView):
    """Base for what only the signed-in desk may use (D-054, D-055)."""

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


# How many recent deliveries the demo page's log panel shows.
WEBHOOK_LOG_DISPLAY_LIMIT = 20


class WebhookReceiverView(APIView):
    """
    POST /api/demo/webhook-receiver/<supplier_id>/

    Stands in for one supplier's system (no real supplier is contacted). The
    seed command points each seeded supplier's webhook_url here, so
    webhooks.dispatch_event's outbound POST lands on this same service.

    Independently recomputes the HMAC signature exactly the way a real
    subscriber would (generate_signature over the parsed body, compared
    against X-Webhook-Signature with a constant-time comparison) rather
    than trusting the header. That's the same verification trace_phase3's
    verify_last_delivery() did in a throwaway test script; here it's real
    code, and the result (valid or not) is what gets logged and shown.
    """

    # A signature proves who sent it, so no sign-in or password is read here (D-089).
    authentication_classes = []

    def post(self, request, supplier_id):
        supplier = get_object_or_404(Supplier, pk=supplier_id)
        body = request.data
        expected_signature = generate_signature(body, supplier_secret(supplier.pk))
        received_signature = request.headers.get("X-Webhook-Signature", "")
        signature_valid = hmac.compare_digest(expected_signature, received_signature)

        WebhookDeliveryLog.objects.create(
            supplier=supplier,
            event_type=body.get("event_type", request.headers.get("X-Webhook-Event", "unknown")),
            payload=body,
            signature_valid=signature_valid,
        )

        return Response({"received": True, "signature_valid": signature_valid}, status=status.HTTP_200_OK)


class WebhookLogView(DeskAPIView):
    """
    GET /api/demo/webhook-log/

    The most recent WebhookDeliveryLog entries, newest first (model's
    default ordering), for the demo page to poll after submitting a
    receiving event -- this is what makes the webhook log feel "live"
    without actual push/websocket infrastructure.
    """

    def get(self, request):
        deliveries = WebhookDeliveryLog.objects.select_related("supplier")[:WEBHOOK_LOG_DISPLAY_LIMIT]
        return Response(WebhookDeliveryLogSerializer(deliveries, many=True).data)


class FailedWebhookView(DeskAPIView):
    """
    GET /api/demo/failed-webhooks/

    Every webhook not yet delivered, oldest first, for the demo page's "Not delivered" list.
    """

    def get(self, request):
        records = OutboundWebhook.objects.exclude(status=OutboundWebhook.Status.DELIVERED).select_related("supplier")
        return Response(
            [
                {
                    "id": record.pk,
                    "event_type": record.event_type,
                    "supplier_name": record.supplier.name,
                    "attempts": record.attempts,
                    "error": record.last_error,
                    "state": record.status,
                    "next_attempt_at": record.next_attempt_at,
                    "payload": {"data": record.data},
                }
                for record in records
            ]
        )


class DeliveryWarningView(DeskAPIView):
    """GET /api/demo/delivery-warning/ -- what suppliers have not been told, for the desk's warning."""

    def get(self, request):
        return Response(undelivered_summary())


class ResendWebhookView(DeskAPIView):
    """POST /api/demo/failed-webhooks/<pk>/resend/ -- one retry of one webhook."""

    def post(self, request, pk):
        records = OutboundWebhook.objects.exclude(status=OutboundWebhook.Status.DELIVERED).select_related("supplier")
        error = send_outbound(get_object_or_404(records, pk=pk), manual=True)
        if error is None:
            return Response({"delivered": False, "busy": True, "error": "This one is already being sent."})
        return Response({"delivered": not error, "error": error})


class DeliveryHistoryView(DeskAPIView):
    """
    GET /api/demo/order-lines/<pk>/deliveries/

    Every delivery recorded against one order line, newest first (D-060).
    Signed in only, as it names who recorded each one (D-061).
    """

    def get(self, request, pk):
        line = get_object_or_404(OrderLine, pk=pk)
        events = (
            line.receiving_events.select_related("received_by")
            .prefetch_related("cancellations__cancelled_by", "cancellations__restored_by")
            .order_by("-received_at", "-id")
        )
        return Response(
            {
                "can_restore": request.user.is_staff,
                "deliveries": [
                    {
                        "id": event.pk,
                        "can_cancel": event.may_be_cancelled_by(request.user),
                        "cancellation": self._cancellation(event.open_cancellation),
                        "cancellations": [self._cancellation(c) for c in event.cancellations.all()],
                        "received_at": event.received_at,
                        "quantity": event.quantity,
                        "condition": event.condition,
                        "condition_display": event.get_condition_display(),
                        "supplier_note": event.supplier_note,
                        "received_by": event.received_by.get_username() if event.received_by else None,
                    }
                    for event in events
                ]
            }
        )

    @staticmethod
    def _cancellation(cancellation):
        """Who took a delivery back, when and why, and who restored it; None for none."""
        if cancellation is None:
            return None
        restorer = cancellation.restored_by
        return {
            "restored_by": restorer.get_username() if restorer else None,
            "restored_at": cancellation.restored_at,
            "reason": cancellation.reason,
            "cancelled_by": cancellation.cancelled_by.get_username(),
            "cancelled_at": cancellation.cancelled_at,
        }


class DemoPageView(LoginRequiredMixin, TemplateView):
    """
    GET /demo/

    The Phase 6 page itself: a form to submit a receiving event against
    an existing OrderLine, plus a panel that polls WebhookLogView so you
    can watch a delivery appear right after submitting. Deliberately
    plain -- server-rendered order-line list, vanilla fetch() for the two
    dynamic parts, no build step, no framework.
    """

    template_name = "supplier_graph/demo.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["status_labels"] = dict(OrderLine.Status.choices)
        context["order_lines"] = (
            OrderLine.objects.select_related(
                "purchase_order", "supplier_part__part", "supplier_part__supplier"
            )
            .annotate(delivery_count=Count("receiving_events"))
            .order_by("purchase_order__po_number", "id")
        )
        # One query for every line's "Who else supplies this?" count (D-051).
        per_part = Counter(SupplierPart.objects.values_list("part_id", flat=True))
        for line in context["order_lines"]:
            line.other_suppliers = per_part[line.supplier_part.part_id] - 1
        counts = Counter(line.status for line in context["order_lines"])
        context["tiles"] = [{"value": "all", "label": "All lines", "count": len(context["order_lines"])}] + [
            {"value": value, "label": label, "count": counts[value]} for value, label in OrderLine.Status.choices
        ]
        return context
