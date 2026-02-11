"""Factory: WhatsApp provider instantiation from config.

Returns Meta WhatsApp Cloud API adapter (Twilio has been replaced).
"""

from __future__ import annotations

from app.domain.ports import WhatsAppProvider
from app.infrastructure.whatsapp.meta_adapter import MetaWhatsAppAdapter


def create_whatsapp_provider() -> WhatsAppProvider:
    """Factory function — returns the Meta WhatsApp adapter."""
    return MetaWhatsAppAdapter()
