"""
Webhook dispatcher: signs an outbound event payload with HMAC-SHA256 and
POSTs it to a subscriber, so the subscriber can verify the delivery
actually came from this service and wasn't altered in transit.

Each supplier has its own URL (Supplier.webhook_url) and its own secret
(supplier_secret). There is no registration page, delivery audit or retry
logic.
"""

import hashlib
import hmac
import json
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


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


def dispatch_event(event_type: str, data: dict, *, url: str, secret: str) -> None:
    """
    Sign one event with the supplier's secret and POST it to their URL.

    Call this AFTER the triggering transaction.atomic() block has
    committed, not from inside it — this makes a real network request,
    and holding a DB transaction open for the duration of an outbound
    HTTP call ties a lock's lifetime to a dependency this process
    doesn't control.

    If the supplier has no URL, logs and returns rather than raising — it
    shouldn't break the receiving flow that triggered this event.
    """
    if not url:
        logger.info("supplier has no webhook URL; skipping %s", event_type)
        return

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
        )
        logger.info(
            "webhook %s -> %s (%s)",
            event_type, url, response.status_code,
        )
    except requests.exceptions.RequestException as exc:
        logger.warning("webhook %s delivery to %s failed: %s", event_type, url, exc)
