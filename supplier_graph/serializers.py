from rest_framework import serializers

from .models import OrderLine, ReceivingEvent, SupplierPart, WebhookDeliveryLog

# The most one delivery can record (D-100). Without a limit, a huge figure
# overflows the line's total into an inexact number.
MAX_QUANTITY_PER_DELIVERY = 1_000_000


class ReceivingEventCreateSerializer(serializers.ModelSerializer):
    """
    Validates the inbound receipt. Deliberately only exposes the fields a
    caller should be supplying — order_line, quantity, condition, supplier_note,
    and an optional one-off submission_id.
    quantity_received / status updates on OrderLine are not writable here;
    those are derived, inside the view, from accepted ReceivingEvents only.
    """

    # Declared here so that a repeat reaches the view instead of failing as "not unique" (D-066).
    submission_id = serializers.UUIDField(required=False)

    class Meta:
        model = ReceivingEvent
        fields = ["order_line", "quantity", "condition", "supplier_note", "submission_id"]

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("quantity must be greater than zero.")
        if value > MAX_QUANTITY_PER_DELIVERY:
            raise serializers.ValidationError(
                f"Enter {MAX_QUANTITY_PER_DELIVERY:,} units or fewer for one delivery."
            )
        return value


class DeliveryCancelSerializer(serializers.Serializer):
    """Why a delivery is being cancelled; blank does not count (D-072)."""

    reason = serializers.CharField(max_length=500)


class OrderLineStatusSerializer(serializers.ModelSerializer):
    """Read-only summary of an OrderLine's current state, returned after a receipt is recorded."""

    class Meta:
        model = OrderLine
        fields = ["id", "purchase_order", "supplier_part", "quantity_ordered", "quantity_received", "status"]
        read_only_fields = fields


class ReceivingEventSerializer(serializers.ModelSerializer):
    """Read-only representation of a persisted ReceivingEvent, for the response body."""

    received_by = serializers.SlugRelatedField(slug_field="username", read_only=True)

    class Meta:
        model = ReceivingEvent
        fields = ["id", "order_line", "quantity", "condition", "supplier_note", "received_at", "received_by"]
        read_only_fields = fields


class PartSupplierSerializer(serializers.ModelSerializer):
    """
    Phase 4: one supplier's terms for a given part, as returned by
    PartSuppliersView ("which suppliers can provide part X" / "who else
    supplies this part"). Reads across the SupplierPart -> Supplier join
    that view's select_related("supplier") already fetched, so these
    `source="supplier.*"` lookups don't trigger their own queries.
    """

    supplier_id = serializers.IntegerField(source="supplier.id")
    supplier_name = serializers.CharField(source="supplier.name")
    contact_email = serializers.EmailField(source="supplier.contact_email")
    certification_level_display = serializers.CharField(source="get_certification_level_display")

    class Meta:
        model = SupplierPart
        fields = [
            "supplier_id",
            "supplier_name",
            "contact_email",
            "lead_time_days",
            "certification_level",
            "certification_level_display",
            "unit_price",
        ]
        read_only_fields = fields


class SupplierCertificationSerializer(serializers.ModelSerializer):
    """
    Phase 4: one part a supplier is on file for, as returned by
    SupplierCertificationsView ("what's the certification status for
    supplier Y"). certification_level lives on SupplierPart, not Supplier
    -- a supplier can hold a different certification per part -- so this
    is one row per part, not a single status for the supplier.
    """

    part_sku = serializers.CharField(source="part.sku")
    part_name = serializers.CharField(source="part.name")
    certification_level_display = serializers.CharField(source="get_certification_level_display")

    class Meta:
        model = SupplierPart
        fields = [
            "part_sku",
            "part_name",
            "lead_time_days",
            "certification_level",
            "certification_level_display",
            "unit_price",
        ]
        read_only_fields = fields


class WebhookDeliveryLogSerializer(serializers.ModelSerializer):
    """Read-only representation of a logged webhook delivery, for the demo page's polling endpoint."""

    supplier_name = serializers.CharField(source="supplier.name", read_only=True, default=None)

    class Meta:
        model = WebhookDeliveryLog
        fields = ["id", "supplier_name", "event_type", "payload", "signature_valid", "received_at"]
        read_only_fields = fields
