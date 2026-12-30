from django.db import IntegrityError, transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    OrderLine,
    OutboundWebhook,
    Part,
    ReceivingEvent,
    Supplier,
    SupplierPart,
)
from .order_status import update_order_status
from .serializers import (
    OrderLineStatusSerializer,
    PartSupplierSerializer,
    ReceivingEventCreateSerializer,
    ReceivingEventSerializer,
    SupplierCertificationSerializer,
)
from .webhooks import claim, dispatch_event, record_result, supplier_secret

# Phase 3: which order_line.* webhook event (if any) a given OrderLine.Status
# maps to. PENDING has no event -- nothing has happened yet from a
# subscriber's point of view.
_STATUS_EVENT_TYPES = {
    OrderLine.Status.PARTIAL: "order_line.partial",
    OrderLine.Status.RECEIVED: "order_line.received",
    OrderLine.Status.FLAGGED: "order_line.flagged",
}


class ReceivingEventCreateView(APIView):
    """
    POST /api/receiving-events/

    Records a ReceivingEvent against an OrderLine and, in the same atomic
    transaction, recomputes that line's quantity_received and status, and its
    purchase order's status. The
    status/quantity update intentionally happens here rather than via a
    signal, so the transaction boundary is explicit and visible rather
    than implicit in a receiver function elsewhere.

    A repeat of a submission_id records nothing and answers with the
    delivery already saved (D-065, D-066).
    """

    # Signed-in people only. Session login also means the CSRF token is checked (D-054).
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ReceivingEventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        details = serializer.validated_data
        submission_id = details.get("submission_id")

        order_line = get_object_or_404(
            OrderLine.objects.select_related("purchase_order__supplier", "supplier_part__part"),
            pk=details["order_line"].pk,
        )

        try:
            with transaction.atomic():
                event = serializer.save(received_by=request.user)
                self._apply_receipt(order_line, event)
                order = order_line.purchase_order
                update_order_status(order)
                webhook = self._queue_status_event(order_line, event)
        except IntegrityError:
            # The unique id refuses a repeat, however close together the two copies arrive.
            recorded = self._recorded(submission_id)
            if recorded is None:
                raise
            return self._repeat(recorded, details)

        # Fired after the transaction above has committed, deliberately
        # outside transaction.atomic() -- this is a network call, and a
        # webhook subscriber being slow or down shouldn't hold the DB
        # transaction (or its locks) open while we wait on it.
        self._dispatch_status_event(order_line, webhook)

        return Response(self._summary(event, order_line), status=status.HTTP_201_CREATED)

    @staticmethod
    def _recorded(submission_id):
        """The delivery already saved under this id, if there is one."""
        if submission_id is None:
            return None
        return (
            ReceivingEvent.objects.select_related("order_line__purchase_order", "received_by")
            .filter(submission_id=submission_id)
            .first()
        )

    def _repeat(self, event, details):
        """Answer a repeat; refuse an id that was used for a different delivery."""
        sent = (details["order_line"].pk, details["quantity"], details.get("condition", "good"), details.get("supplier_note", ""))
        if sent != (event.order_line_id, event.quantity, event.condition, event.supplier_note):
            return Response(
                {"submission_id": ["This id was already used for a different delivery. Send a new one."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({**self._summary(event, event.order_line), "duplicate": True})

    @staticmethod
    def _summary(event: ReceivingEvent, order_line: OrderLine) -> dict:
        order = order_line.purchase_order
        return {
            "receiving_event": ReceivingEventSerializer(event).data,
            "order_line": OrderLineStatusSerializer(order_line).data,
            "purchase_order": {
                "po_number": order.po_number,
                "status": order.status,
                "status_display": order.get_status_display(),
            },
        }

    @staticmethod
    def _apply_receipt(order_line: OrderLine, event: ReceivingEvent) -> None:
        """
        Recompute OrderLine.quantity_received / status from this event.

        Business rule (D-024): only GOOD units count towards
        quantity_received. A DAMAGED or MISMATCHED event adds nothing and
        marks the line FLAGGED; it stays in the delivery history. A GOOD event
        sets the status from the good total against quantity_ordered.

        The database does the adding (D-038): order_line was read before this
        transaction, so another delivery may have been saved since.
        """
        if event.condition in (
            ReceivingEvent.Condition.DAMAGED,
            ReceivingEvent.Condition.MISMATCHED,
        ):
            order_line.refresh_from_db(fields=["quantity_received"])
            order_line.status = OrderLine.Status.FLAGGED
        else:
            OrderLine.objects.filter(pk=order_line.pk).update(
                quantity_received=F("quantity_received") + event.quantity
            )
            order_line.refresh_from_db(fields=["quantity_received"])
            if order_line.quantity_received >= order_line.quantity_ordered:
                order_line.status = OrderLine.Status.RECEIVED
            else:
                order_line.status = OrderLine.Status.PARTIAL

        order_line.save(update_fields=["status"])

    @staticmethod
    def _queue_status_event(order_line: OrderLine, event: ReceivingEvent):
        """
        Build the order_line.* webhook (if any) for order_line's CURRENT
        status -- i.e. after _apply_receipt has already updated and saved
        it. No event for PENDING (nothing's happened yet).

        Returns (event_type, data, record). For a supplier with a URL the
        record is saved as pending, inside the caller's transaction, so a
        send that fails or never happens can be retried (D-039).
        """
        event_type = _STATUS_EVENT_TYPES.get(order_line.status)
        if event_type is None:
            return

        # Only the supplier who holds this order is told about it (D-031).
        supplier = order_line.purchase_order.supplier
        data = {
            "order_line_id": order_line.pk,
            "purchase_order": order_line.purchase_order.po_number,
            "sku": order_line.supplier_part.part.sku,
            "quantity_ordered": order_line.quantity_ordered,
            "quantity_received": order_line.quantity_received,
            "quantity_over": order_line.quantity_over,
            "status": order_line.status,
            "receiving_event_id": event.pk,
            "condition": event.condition,
            "supplier_note": event.supplier_note,
        }
        record = None
        if supplier.webhook_url:
            record = OutboundWebhook.objects.create(supplier=supplier, event_type=event_type, data=data)
        return event_type, data, record

    @staticmethod
    def _dispatch_status_event(order_line: OrderLine, webhook) -> None:
        """Send what _queue_status_event built, and note the result."""
        if webhook is None:
            return
        event_type, data, record = webhook
        supplier = order_line.purchase_order.supplier
        # The retry loop may have taken it in the moment since the commit (D-046).
        if record is not None and not claim(record):
            return
        error = dispatch_event(
            event_type, data, url=supplier.webhook_url, secret=supplier_secret(supplier.pk)
        )
        if record is not None:
            record_result(record, error)


class PartSuppliersView(APIView):
    """
    GET /api/parts/<sku>/suppliers/

    Phase 4: "which suppliers can provide part X" and "who else supplies
    this part if the primary is delayed" are the same query shape -- every
    SupplierPart row for this part, ranked fastest-lead-time first. Pass
    ?exclude_supplier=<id> to drop one supplier (typically the one that's
    currently delayed) from the results, which is what turns this into
    the "who else" query.

    select_related("supplier") does the Part -> SupplierPart -> Supplier
    walk in the same query as the initial SupplierPart lookup, instead of
    issuing one extra SELECT per row to fetch its supplier (an N+1). The
    Hunter trace for this endpoint is paired with Django's query log
    (django.db.connection.queries) to confirm only one query runs.

    Needs a signed-in session: supplier prices and contacts are confidential (D-063).
    """

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, sku):
        part = get_object_or_404(Part, sku=sku)

        supplier_parts = (
            SupplierPart.objects.filter(part=part)
            .select_related("supplier")
            .order_by("lead_time_days")
        )

        exclude_supplier = request.query_params.get("exclude_supplier")
        if exclude_supplier:
            supplier_parts = supplier_parts.exclude(supplier_id=exclude_supplier)

        return Response(
            {
                "part": {"sku": part.sku, "name": part.name},
                "suppliers": PartSupplierSerializer(supplier_parts, many=True).data,
            }
        )


class SupplierCertificationsView(APIView):
    """
    GET /api/suppliers/<pk>/certifications/

    Phase 4: "what's the certification status for supplier Y" -- every
    part this supplier is on file for, with the certification level and
    lead time agreed for that specific part. Certification lives on
    SupplierPart, not Supplier, because a supplier can hold ISO 9001 on
    one part and nothing on another -- there is no single certification
    status for a supplier as a whole, so this returns a list, not a
    scalar field.

    select_related("part") does the Supplier -> SupplierPart -> Part walk
    in one query; without it, each row would issue its own SELECT for
    `part` when the serializer reads part.sku / part.name.

    Needs a signed-in session: supplier prices and contacts are confidential (D-063).
    """

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        supplier = get_object_or_404(Supplier, pk=pk)

        supplier_parts = (
            SupplierPart.objects.filter(supplier=supplier)
            .select_related("part")
            .order_by("part__sku")
        )

        return Response(
            {
                "supplier": {"id": supplier.pk, "name": supplier.name},
                "parts": SupplierCertificationSerializer(supplier_parts, many=True).data,
            }
        )
