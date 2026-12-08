# =============================================================================
# OWNER: M3 (Integration / QA)
# File:  sms_app/services/textbee.py
# What:  Everything that talks to the TextBee API:
#          send_sms()          -> hand a message to TextBee
#          get_batch_status()  -> ask TextBee what happened to it
#          check_connection()  -> is the API key working? (navbar dot)
#        Every problem is turned into a TextBeeError with a friendly message.
#        The API key is never shown to users or written to the logs.
# Docs:  https://textbee.dev/docs
# =============================================================================

import logging
from dataclasses import dataclass

import requests
from django.conf import settings

logger = logging.getLogger("sms_app")

# Friendly messages shown to the user (same wording as the project plan)
MSG_NOT_CONFIGURED = "SMS service isn't set up. Contact the admin."
MSG_BAD_KEY = "SMS service isn't set up correctly. Contact the admin."
MSG_NO_DEVICE = "The gateway phone isn't connected."
MSG_LIMIT = "Daily SMS limit reached. Try again tomorrow."
MSG_NETWORK = "Couldn't reach the SMS service. Check your connection."
MSG_REJECTED = "The SMS provider rejected this message."

# TextBee message status  ->  our app's status (see SMSMessage.Status)
STATUS_MAP = {
    "pending": "submitted",
    "dispatched": "submitted",
    "sent": "sent",
    "delivered": "delivered",
    "failed": "failed",
    "delivery_failed": "failed",
    "unknown": "unknown",
}


class TextBeeError(Exception):
    """A problem talking to TextBee. `user_message` is safe to show on screen."""

    def __init__(self, user_message, detail=""):
        super().__init__(user_message)
        self.user_message = user_message
        self.detail = detail  # for the server log only


@dataclass
class SendResult:
    batch_id: str
    provider_message: str


@dataclass
class StatusResult:
    status: str        # one of our app statuses, e.g. "sent"
    error_reason: str  # filled in when TextBee reports a failure


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def _config():
    """Read TextBee settings from .env, or fail early with a clear message."""
    api_key = settings.TEXTBEE_API_KEY
    device_id = settings.TEXTBEE_DEVICE_ID
    if not api_key or not device_id:
        raise TextBeeError(MSG_NOT_CONFIGURED, "TEXTBEE_API_KEY or TEXTBEE_DEVICE_ID is empty")
    return settings.TEXTBEE_BASE_URL, api_key, device_id


def _headers(api_key):
    return {"x-api-key": api_key, "Content-Type": "application/json"}


def _request(method, url, api_key, timeout=None, **kwargs):
    """Send one HTTP request and turn network problems into TextBeeError."""
    try:
        return requests.request(
            method,
            url,
            headers=_headers(api_key),
            timeout=timeout or settings.TEXTBEE_TIMEOUT,
            **kwargs,
        )
    except requests.Timeout as exc:
        raise TextBeeError(MSG_NETWORK, f"timeout: {exc}") from exc
    except requests.RequestException as exc:
        raise TextBeeError(MSG_NETWORK, f"network error: {exc.__class__.__name__}") from exc


def _json(response):
    try:
        return response.json()
    except ValueError:
        return {}


def _raise_for_error(response):
    """Map TextBee error replies (400/401/429/...) to friendly messages."""
    if response.status_code < 400:
        return
    body = _json(response)
    reason = str(body.get("error") or body.get("message") or "")[:200]
    detail = f"HTTP {response.status_code}: {reason}"

    if response.status_code in (401, 403):
        raise TextBeeError(MSG_BAD_KEY, detail)
    if response.status_code == 429:
        raise TextBeeError(MSG_LIMIT, detail)
    if response.status_code == 400 and "device" in reason.lower():
        raise TextBeeError(MSG_NO_DEVICE, detail)
    raise TextBeeError(MSG_REJECTED, detail)


# -----------------------------------------------------------------------------
# Public functions used by the views
# -----------------------------------------------------------------------------
def send_sms(recipient, message):
    """Hand one SMS to TextBee. Returns SendResult or raises TextBeeError.

    A successful reply only means TextBee ACCEPTED the message ("Submitted").
    It does not mean the message was delivered.
    """
    base_url, api_key, device_id = _config()

    payload = {"recipients": [recipient], "message": message, "deviceId": device_id}
    if settings.TEXTBEE_SIM_SLOT.isdigit():
        payload["simSlotIndex"] = int(settings.TEXTBEE_SIM_SLOT)  # 0 = SIM 1, 1 = SIM 2

    response = _request("POST", f"{base_url}/gateway/send-sms", api_key, json=payload)

    # Older TextBee route, used only if the newer one is not available.
    if response.status_code == 404:
        response = _request(
            "POST", f"{base_url}/gateway/devices/{device_id}/send-sms", api_key, json=payload
        )

    _raise_for_error(response)

    data = _json(response).get("data") or {}
    if data.get("success") is False:
        raise TextBeeError(MSG_REJECTED, f"success=false: {data.get('message', '')}")

    batch_id = str(data.get("smsBatchId") or data.get("_id") or "")
    logger.info("SMS submitted to TextBee (batch %s)", batch_id or "n/a")
    return SendResult(batch_id=batch_id, provider_message=str(data.get("message", "")))


def get_batch_status(batch_id, timeout=None):
    """Ask TextBee for the latest status of a sent batch (one message per batch)."""
    base_url, api_key, device_id = _config()
    response = _request(
        "GET", f"{base_url}/gateway/devices/{device_id}/sms-batch/{batch_id}", api_key, timeout=timeout
    )
    _raise_for_error(response)

    body = _json(response)
    data = body.get("data", body) or {}
    messages = data.get("messages") or data.get("sms") or []

    if messages:
        first = messages[0]
        provider_status = str(first.get("status", "")).lower()
        reason = (
            first.get("errorMessage")
            or first.get("errorName")
            or first.get("deviceMessage")
            or ""
        )
    else:
        provider_status = _status_from_counts(data)
        reason = ""

    status = STATUS_MAP.get(provider_status, "unknown")
    error_reason = str(reason)[:200] if status == "failed" else ""
    return StatusResult(status=status, error_reason=error_reason)


def _status_from_counts(data):
    """Fallback when TextBee returns only counts for the batch."""
    for key, status in (
        ("deliveredCount", "delivered"),
        ("failureCount", "failed"),
        ("sentCount", "sent"),
        ("dispatchedCount", "dispatched"),
        ("pendingCount", "pending"),
    ):
        if (data.get(key) or 0) > 0:
            return status
    return "unknown"


def check_connection():
    """Return True if the API key works (used for the green/red navbar dot)."""
    try:
        base_url, api_key, _device_id = _config()
        response = _request("GET", f"{base_url}/gateway/stats", api_key, timeout=4)
        return response.status_code == 200
    except TextBeeError:
        return False
