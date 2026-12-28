from django.core.management.base import BaseCommand

from supplier_graph.models import OutboundWebhook
from supplier_graph.webhooks import send_outbound


class Command(BaseCommand):
    help = "Resend every supplier webhook that has not been delivered (D-040)."

    def handle(self, *args, **options):
        records = list(
            OutboundWebhook.objects.exclude(status=OutboundWebhook.Status.DELIVERED).select_related("supplier")
        )
        delivered = sum(not send_outbound(record) for record in records)
        self.stdout.write(
            f"Resent {len(records)}: {delivered} delivered, {len(records) - delivered} still not delivered."
        )
