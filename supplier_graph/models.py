from django.conf import settings
from django.db import models


class Supplier(models.Model):
    """A company that can provide parts against purchase orders."""
    name = models.CharField(max_length=200)
    contact_email = models.EmailField(blank=True)
    # Where this supplier's order_line.* events are sent; blank sends nothing.
    webhook_url = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Part(models.Model):
    """A component or material the system tracks orders and receipts for."""
    sku = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    def __str__(self):
        return f"{self.sku} — {self.name}"


class CertificationLevel(models.TextChoices):
    NONE = "none", "No certification on file"
    STANDARD = "standard", "Standard"
    ISO_9001 = "iso_9001", "ISO 9001"
    AS_9100 = "as_9100", "AS9100 (aerospace)"


class SupplierPart(models.Model):
    """
    The graph edge: which supplier can provide which part, and on what terms.
    This is the table the knowledge-graph queries in Phase 4 walk across —
    "who else supplies this part" is a query over SupplierPart rows sharing
    a part, filtered/ranked by lead_time_days and certification_level.
    """
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name="supplier_parts")
    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="supplier_parts")
    lead_time_days = models.PositiveIntegerField()
    certification_level = models.CharField(
        max_length=20,
        choices=CertificationLevel.choices,
        default=CertificationLevel.NONE,
    )
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    class Meta:
        unique_together = ("supplier", "part")

    def __str__(self):
        return f"{self.supplier} → {self.part} ({self.lead_time_days}d)"


class PurchaseOrder(models.Model):
    """An open commitment to a supplier for one or more parts."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        PARTIAL = "partial", "Partially received"
        RECEIVED = "received", "Fully received"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
    po_number = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    expected_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.po_number


class OrderLine(models.Model):
    """
    One part/quantity commitment within a purchase order. Tied to the
    specific SupplierPart agreement it was sourced from, not just to
    'part' and 'supplier' independently — that keeps the lead-time and
    certification terms this line was ordered under traceable.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PARTIAL = "partial", "Partially received"
        RECEIVED = "received", "Received"
        FLAGGED = "flagged", "Flagged / discrepancy"

    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    supplier_part = models.ForeignKey(SupplierPart, on_delete=models.PROTECT, related_name="order_lines")
    quantity_ordered = models.PositiveIntegerField()
    quantity_received = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    def __str__(self):
        return f"{self.purchase_order.po_number} / {self.supplier_part.part.sku}"

    @property
    def quantity_over(self):
        """Good units received beyond what was ordered (D-036)."""
        return max(self.quantity_received - self.quantity_ordered, 0)


class OutboundWebhook(models.Model):
    """
    One webhook addressed to one supplier, kept so that a send that did not
    arrive can be retried (D-039). Saved as pending with the delivery it
    reports; claimed before each send, then marked delivered, failed or given up.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Not sent yet"
        SENDING = "sending", "Being sent"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"
        GIVEN_UP = "given_up", "Given up"

    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name="outbound_webhooks")
    event_type = models.CharField(max_length=100)
    # The "data" part of the body, resent unchanged (D-041).
    data = models.JSONField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # When a sender claimed it (D-046), and when the loop may next try (D-044).
    claimed_at = models.DateTimeField(null=True, blank=True)
    next_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.event_type} to {self.supplier} ({self.status})"


class RetryHeartbeat(models.Model):
    """The one row saying when `retry_webhooks --watch` last showed it was alive (D-091)."""

    seen_at = models.DateTimeField()

    def __str__(self):
        return f"Retry loop seen at {self.seen_at:%H:%M:%S}"


class WebhookDeliveryLog(models.Model):
    """
    Phase 6 demo-only record of a webhook delivery. Not a real delivery
    audit trail (no retry tracking) -- this exists purely
    so the demo page has something to poll and display as "the webhook
    log," proving end to end that dispatch_event's outbound POST actually
    arrived and carried a signature this same service can independently
    verify. Populated by WebhookReceiverView, which plays the part of an
    external subscriber receiving its own service's webhook.
    """

    # Which supplier's stand-in receiver got it; empty for rows from before D-031.
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL)
    event_type = models.CharField(max_length=100)
    payload = models.JSONField()
    signature_valid = models.BooleanField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.event_type} ({'valid' if self.signature_valid else 'INVALID'} sig) @ {self.received_at:%H:%M:%S}"


class SignInAttempts(models.Model):
    """
    Wrong passwords in a row for one user name, and until when it is locked
    (D-084). Kept for names with no account too, so they look no different.
    """

    username = models.CharField(max_length=150, unique=True)
    failures = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "sign-in attempts record"

    def __str__(self):
        return self.username


class ReceivingEvent(models.Model):
    """
    Append-only audit record of a receipt against an order line. Never
    updated or deleted after creation — OrderLine.quantity_received and
    .status are the current-state summary; this table is the history that
    summary is derived from. Mirrors the InventoryTransaction discipline
    from fishbowl-clone.
    """

    class Condition(models.TextChoices):
        GOOD = "good", "Good"
        DAMAGED = "damaged", "Damaged"
        MISMATCHED = "mismatched", "Mismatched / wrong item"

    order_line = models.ForeignKey(OrderLine, on_delete=models.PROTECT, related_name="receiving_events")
    quantity = models.PositiveIntegerField()
    condition = models.CharField(max_length=20, choices=Condition.choices, default=Condition.GOOD)
    supplier_note = models.CharField(max_length=500, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)
    # One-off id sent with the submission, so that a repeat is not counted again (D-065).
    submission_id = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    # Who recorded it; empty for deliveries from before logins (D-056).
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="receiving_events"
    )

    def __str__(self):
        return f"{self.quantity} received on {self.order_line} ({self.condition})"

    def may_be_cancelled_by(self, user):
        """
        Employees cancel only what they recorded; supervisors (staff) anyone's
        (D-081). With no recorder on file, only a supervisor can (D-082).
        """
        return user.is_staff or self.received_by_id == user.pk

    @property
    def open_cancellation(self):
        """The cancellation that stops this delivery counting, if there is one."""
        return next((c for c in self.cancellations.all() if c.restored_at is None), None)


class DeliveryCancellation(models.Model):
    """
    A delivery recorded wrongly and taken back (D-069). The delivery itself is
    left as it was. It does not count while it has a cancellation that has not
    been restored; every cancellation and restore stays on record (D-079).
    """

    receiving_event = models.ForeignKey(ReceivingEvent, on_delete=models.PROTECT, related_name="cancellations")
    reason = models.CharField(max_length=500)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="delivery_cancellations"
    )
    cancelled_at = models.DateTimeField(auto_now_add=True)
    restored_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="delivery_restores"
    )
    restored_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["cancelled_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["receiving_event"],
                condition=models.Q(restored_at__isnull=True),
                name="one_open_cancellation_per_delivery",
            )
        ]

    def __str__(self):
        return f"Cancelled: {self.receiving_event}"
