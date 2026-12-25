"""whatsapp_webhook.py — Canal real da Meta Cloud API.

GET: verificação de subscrição (hub.challenge). POST: inbound — verifica a
assinatura HMAC, admite os eventos na fila durável (dedupe, limites e
retenção no banco) e responde só depois do commit. Nenhuma regra de negócio
aqui: o worker (`python -m app.whatsapp_worker`) processa e envia.
"""

import json
import logging
import re
from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.services.whatsapp_dominio import normaliza_telefone
from app.services.whatsapp_payload import assinatura_valida
from app.whatsapp_metricas import registrar
from app.whatsapp_worker import EventoWhatsapp, admitir_lote, politicas_de_settings

logger = logging.getLogger(__name__)
router = APIRouter()

_MESSAGE_ID_RE = re.compile(r"^[\x21-\x7e]{1,512}$")
_TIPO_RE = re.compile(r"[a-z_]{1,64}")


@router.get("/webhook", response_class=PlainTextResponse)
async def verificar_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    """Verificação de subscrição da Meta: ecoa o challenge se o token bater."""
    if (
        hub_mode == "subscribe"
        and settings.WHATSAPP_VERIFY_TOKEN
        and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN
    ):
        return PlainTextResponse(hub_challenge or "")
    raise HTTPException(status_code=403, detail="Verificação inválida.")


async def _ler_corpo_limitado(request: Request, maximo: int) -> bytes | None:
    """Lê o corpo da requisição em fluxo e devolve None se exceder o limite."""
    bruto_tamanho = request.headers.get("content-length")
    if bruto_tamanho is not None:
        limpo = bruto_tamanho.strip()
        if limpo.isascii() and limpo.isdecimal():
            try:
                if int(limpo) > maximo:
                    return None
            except ValueError:
                pass
    corpo = bytearray()
    async for pedaco in request.stream():
        if len(corpo) + len(pedaco) > maximo:
            return None
        corpo.extend(pedaco)
    return bytes(corpo)


def _contar_candidatos(payload) -> int:
    if not isinstance(payload, dict):
        return 0
    total = 0
    for entrada in _objetos(payload.get("entry")):
        for alteracao in _objetos(entrada.get("changes")):
            valor = alteracao.get("value")
            if isinstance(valor, dict):
                total += sum(1 for _ in _objetos(valor.get("messages")))
    return total


def _eventos_duraveis(payload, origem_configurada: str) -> tuple[list[EventoWhatsapp], int]:
    eventos: list[EventoWhatsapp] = []
    descartados = 0
    if not isinstance(payload, dict):
        return eventos, descartados
    for entrada in _objetos(payload.get("entry")):
        for alteracao in _objetos(entrada.get("changes")):
            valor = alteracao.get("value")
            if not isinstance(valor, dict):
                continue
            mensagens = list(_objetos(valor.get("messages")))
            if not mensagens:
                continue
            metadata = valor.get("metadata")
            origem = metadata.get("phone_number_id") if isinstance(metadata, dict) else None
            if not origem_configurada or not isinstance(origem, str) or origem != origem_configurada:
                descartados += len(mensagens)
                continue
            for msg in mensagens:
                telefone = msg.get("from")
                message_id = msg.get("id")
                tipo = msg.get("type")
                if not isinstance(telefone, str) or not isinstance(message_id, str) or not isinstance(tipo, str):
                    descartados += 1
                    continue
                telefone = normaliza_telefone(telefone)
                if (
                    not telefone.isascii()
                    or not 8 <= len(telefone) <= 15
                    or not _MESSAGE_ID_RE.fullmatch(message_id)
                    or not _TIPO_RE.fullmatch(tipo)
                ):
                    descartados += 1
                    continue
                carimbo = msg.get("timestamp")
                if (
                    not isinstance(carimbo, str)
                    or not carimbo.isascii()
                    or not carimbo.isdecimal()
                    or len(carimbo) > 12
                ):
                    descartados += 1
                    continue
                try:
                    enviada_em = datetime.fromtimestamp(int(carimbo), timezone.utc)
                except (ValueError, OverflowError, OSError):
                    descartados += 1
                    continue
                if tipo == "text":
                    corpo_texto = msg.get("text")
                    corpo = corpo_texto.get("body") if isinstance(corpo_texto, dict) else None
                    if (
                        not isinstance(corpo, str)
                        or not corpo.strip()
                        or len(corpo) > 4096
                        or "\x00" in corpo
                    ):
                        descartados += 1
                        continue
                    try:
                        corpo.encode("utf-8")
                    except UnicodeEncodeError:
                        descartados += 1
                        continue
                    texto = corpo
                else:
                    texto = None
                eventos.append(EventoWhatsapp(
                    origem, telefone, message_id, tipo, texto, enviada_em,
                ))
    return eventos, descartados


def _objetos(valor):
    return (objeto for objeto in valor if isinstance(objeto, dict)) if isinstance(valor, list) else ()


@router.post("/webhook")
async def receber_webhook_duravel(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    """POST 2b: admite os eventos na fila durável e só então confirma (ACK).

    Nada de LLM nem de envio antes do ACK: o worker processa e envia depois.
    """
    raw = await _ler_corpo_limitado(request, settings.WHATSAPP_2B_MAX_CORPO_BYTES)
    if raw is None:
        return Response(status_code=413)
    if not assinatura_valida(raw, x_hub_signature_256, settings.WHATSAPP_APP_SECRET):
        raise HTTPException(status_code=403, detail="Assinatura inválida.")

    try:
        payload = json.loads(raw)
    except ValueError:
        return Response(status_code=200)

    origem_configurada = settings.WHATSAPP_PHONE_NUMBER_ID
    if not origem_configurada:
        return Response(status_code=503)

    if _contar_candidatos(payload) > settings.WHATSAPP_2B_MAX_CANDIDATOS:
        return Response(status_code=413)

    eventos, descartados = _eventos_duraveis(payload, origem_configurada)
    if descartados > 0:
        registrar(logger, "admissao_descartados", n=descartados, nivel=logging.WARNING)

    if not eventos:
        return Response(status_code=200)

    try:
        reentrega = await admitir_lote(
            db, eventos, politica=politicas_de_settings().admissao,
        )
        await db.commit()
    except Exception:
        await db.rollback()
        return Response(status_code=503)
    return Response(status_code=503 if reentrega else 200)
