"""Adapter: Meta WhatsApp Cloud API.

Implements the WhatsAppProvider port.  Sends a single message to one
subscriber's phone number via the Meta Graph API.

No interactive features, templates, or webhooks — just plain text messages.
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from app.config import settings
from app.domain.ports import WhatsAppProvider

logger = logging.getLogger(__name__)

# Meta Graph API base URL
META_GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


class MetaWhatsAppAdapter(WhatsAppProvider):
    """Sends WhatsApp messages via Meta Cloud API (send-only, plain text)."""

    def __init__(self) -> None:
        self._access_token = settings.meta_access_token
        self._phone_number_id = settings.meta_phone_number_id

        if not self._access_token:
            raise ValueError("META_ACCESS_TOKEN is required but not configured.")
        if not self._phone_number_id:
            raise ValueError("META_PHONE_NUMBER_ID is required but not configured.")

    async def send_message(
        self,
        to_phone: str,
        body: str,
        idempotency_key: str,
    ) -> str:
        """Send a plain text message via Meta WhatsApp Cloud API.

        Args:
            to_phone: Recipient phone number in E.164 format (e.g., "+15551234567")
            body: Message text content
            idempotency_key: Not used by Meta API; kept for interface compatibility

        Returns:
            Message ID from Meta's response (wamid.XXX...)

        Raises:
            httpx.HTTPStatusError: On API errors (4xx, 5xx)
            ValueError: On invalid configuration
        """
        url = f"{META_GRAPH_API_BASE}/{self._phone_number_id}/messages"

        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_phone,
            "type": "text",
            "text": {
                "body": body,
            },
        }

        logger.info("Sending WhatsApp message via Meta to %s", to_phone)

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()

                message_id = data["messages"][0]["id"]
                logger.info(
                    "Meta WhatsApp message sent successfully. message_id=%s, to=%s",
                    message_id,
                    to_phone,
                )
                return message_id

            except httpx.HTTPStatusError as exc:
                logger.error(
                    "Meta API returned error %d: %s",
                    exc.response.status_code,
                    exc.response.text,
                )
                raise
            except KeyError as exc:
                logger.error("Unexpected Meta API response structure: %s", data)
                raise ValueError(f"Invalid Meta API response: missing {exc}") from exc
            except Exception as exc:
                logger.error("Failed to send Meta WhatsApp message: %s", exc)
                raise
