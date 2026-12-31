"""
Webhook dispatcher: signs an outbound event payload with HMAC-SHA256 and
POSTs it to a subscriber, so the subscriber can verify the delivery
actually came from this service and wasn't altered in transit.

Each supplier has its own URL (Supplier.webhook_url) and its own secret
(supplier_secret). Each send is recorded as an OutboundWebhook, which can be
retried (D-039 to D-046) by hand or by `retry_webhooks --watch`. There is no
registration page.
"""

import hashlib
import hmac
import json
import logging
from datetime import timedelta

import requests
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .models import OutboundWebhook, RetryHeartbeat

logger = logging.getLogger(__name__)

# Waits after the 1st, 2nd, 3rd and every later failed attempt (D-044).
BACKOFF = tuple(timedelta(seconds=seconds) for seconds in (30, 120, 600, 3600))
GIVE_UP_AFTER = timedelta(hours=24)
CLAIM_EXPIRES_AFTER = timedelta(seconds=60)
# How long after its last sign of life the retry loop still counts as running (D-091).
HEARTBEAT_STALE_AFTER = timedelta(minutes=2)
# Answers that retrying will not fix (D-045).
HOPELESS_STATUS_CODES = {400, 401, 403, 404, 410}


class SendError(str):
    """A plain-language reason, with what the supplier's answer said about retrying."""

    def __new__(cls, message, status_code=None, retry_after=None):
        error = super().__new__(cls, message)
        error.status_code = status_code
        error.retry_after = retry_after
        return error


def generate_signature(payload: dict, secret: str) -> str:
    """
    HMAC-SHA256 over the payload, serialized with sort_keys=True.

    sort_keys=True is load-bearing, not cosmetic: HMAC signs bytes, and
    dict key order in Python is insertion order, not a stable property
    of the data. A receiver that re-serializes the same payload dict
    without sort_keys=True would get different bytes and compute a
    different signature even though nothing about the actual data
    changed. Both sides of the boundary have to agree on this
    canonicalization rule for the signature to mean anything.
    """
    message = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def supplier_secret(supplier_id: int) -> str:
    """
    The secret shared with one supplier, derived from WEBHOOK_SECRET so that
    no per-supplier secret is stored. One supplier's secret reveals neither
    WEBHOOK_SECRET nor another supplier's.
    """
    message = f"supplier:{supplier_id}".encode("utf-8")
    return hmac.new(settings.WEBHOOK_SECRET.encode("utf-8"), message, hashlib.sha256).hexdigest()


def dispatch_event(event_type: str, data: dict, *, url: str, secret: str) -> str:
    """
    Sign one event with the supplier's secret and POST it to their URL.

    Call this AFTER the triggering transaction.atomic() block has
    committed, not from inside it — this makes a real network request,
    and holding a DB transaction open for the duration of an outbound
    HTTP call ties a lock's lifetime to a dependency this process
    doesn't control.

    Returns "" if the supplier's system answered 2xx, otherwise a
    plain-language reason. It never raises for a failed send, so it cannot
    break the receiving flow that triggered this event.
    """
    if not url:
        logger.info("supplier has no webhook URL; skipping %s", event_type)
        return "This supplier has no webhook URL. Add one, then resend."

    body = {"event_type": event_type, "data": data}
    signature = generate_signature(body, secret)

    try:
        response = requests.post(
            url,
            json=body,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Signature": signature,
                "X-Webhook-Event": event_type,
            },
            timeout=5,
            # A redirect would drop the event: the new address gets a bare GET (D-099).
            allow_redirects=False,
        )
        logger.info(
            "webhook %s -> %s (%s)",
            event_type, url, response.status_code,
        )
    except requests.exceptions.RequestException as exc:
        logger.warning("webhook %s delivery to %s failed: %s", event_type, url, exc)
        return SendError("Could not reach the supplier's system.")
    code = response.status_code
    if 200 <= code < 300:
        return ""
    if 300 <= code < 400:
        return SendError(
            f"The supplier's system redirected to another address (error {code}). Check its webhook URL.",
            status_code=code,
        )
    return SendError(
        f"The supplier's system answered with error {code}.",
        status_code=code,
        retry_after=response.headers.get("Retry-After"),
    )


def claim(record, *, manual=False, due_only=False) -> bool:
    """
    Mark the webhook as being sent, in one conditional update, so only one
    sender gets it (D-046). False means it is someone else's or not eligible.
    A person (manual) may also claim one that was given up.
    """
    now = timezone.now()
    Status = record.Status
    waiting = Q(status__in=[Status.PENDING, Status.FAILED] + ([Status.GIVEN_UP] if manual else []))
    if due_only:
        waiting &= Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now)
    expired = Q(status=Status.SENDING, claimed_at__lte=now - CLAIM_EXPIRES_AFTER)
    claimed = (
        type(record).objects.filter(waiting | expired, pk=record.pk).update(status=Status.SENDING, claimed_at=now)
    )
    if claimed:
        record.refresh_from_db()
    return bool(claimed)


def _retry_wait(attempts, retry_after) -> timedelta:
    wait = BACKOFF[min(attempts, len(BACKOFF)) - 1]
    asked = _seconds(retry_after)
    if asked is not None:
        # Never longer than the webhook is kept trying anyway (D-098).
        wait = max(wait, timedelta(seconds=min(asked, int(GIVE_UP_AFTER.total_seconds()))))
    return wait


def _seconds(retry_after):
    """
    The seconds form of Retry-After, or None. The supplier writes this header,
    so anything else (a date, odd characters, too many digits) is ignored.
    """
    if not (isinstance(retry_after, str) and retry_after.isascii() and retry_after.isdigit()):
        return None
    try:
        return int(retry_after)
    except ValueError:
        return None


def record_result(record, error: str) -> None:
    """Note the outcome of one send attempt; "" means it was delivered."""
    now = timezone.now()
    record.attempts += 1
    record.last_error = error
    record.next_attempt_at = None
    if not error:
        record.status = record.Status.DELIVERED
    elif (
        getattr(error, "status_code", None) in HOPELESS_STATUS_CODES
        or now - record.created_at >= GIVE_UP_AFTER
    ):
        record.status = record.Status.GIVEN_UP
    else:
        record.status = record.Status.FAILED
        record.next_attempt_at = now + _retry_wait(record.attempts, getattr(error, "retry_after", None))
    record.save(update_fields=["attempts", "status", "last_error", "next_attempt_at"])


def send_outbound(record, *, manual=False, due_only=False):
    """
    Claim one recorded webhook, send it to the supplier's current URL and note
    the result. Returns "" if delivered, the reason if not, or None if it could
    not be claimed. Without a URL nothing is sent and no attempt is counted.
    """
    if not claim(record, manual=manual, due_only=due_only):
        return None
    supplier = record.supplier
    error = dispatch_event(
        record.event_type, record.data, url=supplier.webhook_url, secret=supplier_secret(supplier.pk)
    )
    if supplier.webhook_url:
        record_result(record, error)
    else:
        # Release the claim and look again later.
        record.status = record.Status.FAILED
        record.last_error = error
        record.next_attempt_at = timezone.now() + BACKOFF[-1]
        record.save(update_fields=["status", "last_error", "next_attempt_at"])
    return error


def record_heartbeat() -> None:
    RetryHeartbeat.objects.update_or_create(pk=1, defaults={"seen_at": timezone.now()})


def retries_running() -> bool:
    return RetryHeartbeat.objects.filter(seen_at__gt=timezone.now() - HEARTBEAT_STALE_AFTER).exists()


def undelivered_summary() -> dict:
    """
    What suppliers have not been told (D-090): given up, failed, never sent, or
    stopped part-way through a send. One just queued or being sent is not counted.
    """
    Status = OutboundWebhook.Status
    stale = timezone.now() - CLAIM_EXPIRES_AFTER
    untold = OutboundWebhook.objects.filter(
        Q(status__in=[Status.FAILED, Status.GIVEN_UP])
        | Q(status=Status.PENDING, created_at__lte=stale)
        | Q(status=Status.SENDING, claimed_at__lte=stale)
    )
    states = list(untold.values_list("status", "supplier__name"))
    given_up = sum(state == Status.GIVEN_UP for state, _ in states)
    return {
        "given_up": given_up,
        "waiting": len(states) - given_up,
        "suppliers": sorted({name for _, name in states}),
        "retrying": retries_running(),
    }
