import logging
import time

from django.core.management.base import BaseCommand

from supplier_graph.models import OutboundWebhook
from supplier_graph.webhooks import record_heartbeat, send_outbound

logger = logging.getLogger("supplier_graph.retry")

# Counted from the end of one pass, so passes never overlap (D-043).
WAIT_SECONDS = 30


class Command(BaseCommand):
    help = "Send every supplier webhook that is due for a retry; --watch keeps going (D-043)."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Repeat until stopped with Ctrl+C.")

    def handle(self, *args, **options):
        if not options["watch"]:
            self.run_pass()
            return
        self.stdout.write(f"Retrying every {WAIT_SECONDS} seconds. Press Ctrl+C to stop.")
        try:
            while True:
                try:
                    record_heartbeat()
                    self.run_pass(quiet=True, watching=True)
                except Exception:
                    logger.exception("retry pass failed")
                time.sleep(WAIT_SECONDS)
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")

    def run_pass(self, quiet=False, watching=False):
        records = OutboundWebhook.objects.exclude(
            status__in=[OutboundWebhook.Status.DELIVERED, OutboundWebhook.Status.GIVEN_UP]
        ).select_related("supplier")
        sent = delivered = 0
        for record in list(records):
            try:
                if watching:
                    # A long pass of slow sends must not look like a stopped loop (D-091).
                    record_heartbeat()
                error = send_outbound(record, due_only=True)
            except Exception:
                logger.exception("retry of webhook %s failed", record.pk)
                continue
            if error is not None:
                sent += 1
                delivered += not error
        if sent or not quiet:
            self.stdout.write(f"Resent {sent}: {delivered} delivered, {sent - delivered} still not delivered.")
