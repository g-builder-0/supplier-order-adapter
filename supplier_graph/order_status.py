"""The one place a purchase order's status is worked out (D-047, D-048)."""

from .models import OrderLine, PurchaseOrder

# Closing and cancelling are a person's decision, so those are never overwritten.
_WORKED_OUT = (
    PurchaseOrder.Status.OPEN,
    PurchaseOrder.Status.PARTIAL,
    PurchaseOrder.Status.RECEIVED,
)


def update_order_status(order: PurchaseOrder) -> bool:
    """
    Set order's status from its lines' good units. True if it changed.

    A flagged line with all its units does not hold the order open (D-047).
    """
    lines = list(
        OrderLine.objects.filter(purchase_order=order).values_list("quantity_received", "quantity_ordered")
    )
    if lines and all(received >= ordered for received, ordered in lines):
        new = PurchaseOrder.Status.RECEIVED
    elif any(received for received, _ in lines):
        new = PurchaseOrder.Status.PARTIAL
    else:
        new = PurchaseOrder.Status.OPEN

    changed = (
        PurchaseOrder.objects.filter(pk=order.pk, status__in=_WORKED_OUT).exclude(status=new).update(status=new)
    )
    order.refresh_from_db(fields=["status"])
    return bool(changed)
