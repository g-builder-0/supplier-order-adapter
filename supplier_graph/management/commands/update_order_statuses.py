from django.core.management.base import BaseCommand

from supplier_graph.models import PurchaseOrder
from supplier_graph.order_status import update_order_status


class Command(BaseCommand):
    help = "Work out every purchase order's status from its lines (D-050)."

    def handle(self, *args, **options):
        changed = sum(update_order_status(order) for order in PurchaseOrder.objects.all())
        self.stdout.write(f"Updated {changed} purchase order(s).")
