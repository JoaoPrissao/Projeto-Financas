"""whatsapp_payload.py — Parse do payload da Cloud API e verificação HMAC.

Funções puras (sem I/O), isoladas para teste direto. O parse tolera qualquer
forma de payload: no pior caso devolve lista vazia, nunca levanta.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass


@dataclass
class MensagemInbound:
    telefone: str
    message_id: str
    tipo: str
    texto: str | None


def extrair_eventos(payload: dict) -> list[MensagemInbound]:
    if not isinstance(payload, dict):
        return []
    eventos: list[MensagemInbound] = []
    for entry in _lista(payload.get("entry")):
        for change in _lista(entry.get("changes")):
            value = change.get("value") or {}
            for msg in _lista(value.get("messages")):
                evento = _mensagem(msg)
                if evento is not None:
                    eventos.append(evento)
    return eventos


def _mensagem(msg: dict) -> MensagemInbound | None:
    telefone = msg.get("from")
    message_id = msg.get("id")
    tipo = msg.get("type")
    if not telefone or not message_id or not tipo:
        return None
    texto = None
    if tipo == "text":
        texto = (msg.get("text") or {}).get("body")
    return MensagemInbound(
        telefone=telefone, message_id=message_id, tipo=tipo, texto=texto
    )


def _lista(valor) -> list:
    return valor if isinstance(valor, list) else []


def assinatura_valida(raw: bytes, header: str | None, secret: str) -> bool:
    """Confere o X-Hub-Signature-256 (formato 'sha256=<hex>') contra o HMAC do
    corpo cru. Fail-closed: sem header ou sem secret configurado, recusa.

    A comparação é feita em bytes: `compare_digest` levanta TypeError com str
    não-ASCII, e o header vem de fora (latin-1) — comparar str derrubaria a
    request com 500 em vez de recusá-la."""
    if not header or not secret:
        return False
    esperado = "sha256=" + hmac.new(
        secret.encode(), raw, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(esperado.encode(), header.encode())
