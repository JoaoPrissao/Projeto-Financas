"""whatsapp_emissor.py — Envio de mensagens de saída (Graph API) + fake.

Interface provider-agnostic, no molde do Extrator. O adapter real usa httpx
com import lazy; o fake registra os envios em memória para os testes.
"""

from __future__ import annotations

import logging
from typing import Protocol

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmissorWhatsapp(Protocol):
    async def enviar(self, telefone: str, texto: str) -> None: ...


class EmissorFake:
    """Registra os envios em memória (testes)."""

    def __init__(self) -> None:
        self.enviados: list[tuple[str, str]] = []

    async def enviar(self, telefone: str, texto: str) -> None:
        self.enviados.append((telefone, texto))


class EmissorGraphApi:
    def __init__(
        self, token: str, phone_number_id: str, api_version: str
    ) -> None:
        self._token = token
        self._phone_number_id = phone_number_id
        self._api_version = api_version

    async def enviar(self, telefone: str, texto: str) -> None:
        url = (
            f"https://graph.facebook.com/{self._api_version}"
            f"/{self._phone_number_id}/messages"
        )
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {self._token}"},
                json={
                    "messaging_product": "whatsapp",
                    "to": telefone,
                    "type": "text",
                    "text": {"body": texto},
                },
            )
            resp.raise_for_status()


def get_emissor() -> EmissorWhatsapp:
    """Dependency FastAPI: o emissor real. Os testes sobrescrevem com o fake."""
    if not settings.WHATSAPP_TOKEN or not settings.WHATSAPP_PHONE_NUMBER_ID:
        raise RuntimeError("Emissor WhatsApp não configurado.")
    return EmissorGraphApi(
        token=settings.WHATSAPP_TOKEN,
        phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
        api_version=settings.WHATSAPP_API_VERSION,
    )
