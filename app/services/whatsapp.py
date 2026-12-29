import hashlib
import hmac
import logging
from typing import Any
import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


def verify_webhook_signature(payload: bytes, signature_header: str, app_secret: str) -> bool:
    """
    Verify Meta X-Hub-Signature-256 header against the raw request body.
    If app_secret is not configured, verification is skipped (dev mode).
    """
    if not app_secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False

    expected_sig = hmac.new(
        key=app_secret.encode("utf-8"),
        msg=payload,
        digestmod=hashlib.sha256,
    ).hexdigest()
    received_sig = signature_header.split("sha256=", 1)[1].strip()
    return hmac.compare_digest(expected_sig, received_sig)


def extract_incoming_messages(payload: dict[str, Any]) -> list[dict[str, str]]:
    """
    Extract incoming WhatsApp text messages from Meta Cloud API webhook payload.
    Returns list of dicts: {from_number, sender_name, text, message_id, msg_type}.
    """
    messages_out: list[dict[str, str]] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            contacts = {
                c.get("wa_id", ""): c.get("profile", {}).get("name", "")
                for c in value.get("contacts", [])
            }
            for msg in value.get("messages", []):
                sender = msg.get("from", "")
                msg_type = msg.get("type", "")
                text_body = ""
                if msg_type == "text":
                    text_body = msg.get("text", {}).get("body", "")
                messages_out.append(
                    {
                        "from_number": sender,
                        "sender_name": contacts.get(sender, sender),
                        "text": text_body,
                        "message_id": msg.get("id", ""),
                        "msg_type": msg_type,
                    }
                )
    return messages_out


async def send_whatsapp_message(to: str, text: str, settings: Settings) -> dict[str, Any]:
    """Send a WhatsApp text reply via Meta Cloud API."""
    if not settings.whatsapp_access_token or not settings.whatsapp_phone_number_id:
        logger.warning("WhatsApp credentials not configured; skipping send to %s", to)
        return {"skipped": True, "reason": "missing_credentials"}

    url = (
        f"https://graph.facebook.com/{settings.whatsapp_api_version}/"
        f"{settings.whatsapp_phone_number_id}/messages"
    )
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
        "Content-Type": "application/json",
    }
    body = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": False, "body": text},
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, headers=headers, json=body)
        if resp.status_code >= 400:
            logger.error("Meta Cloud API error %s: %s", resp.status_code, resp.text)
        resp.raise_for_status()
        return resp.json()
