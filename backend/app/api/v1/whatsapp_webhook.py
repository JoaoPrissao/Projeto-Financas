"""whatsapp_webhook.py — Canal real da Meta Cloud API.

GET: verificação de subscrição (hub.challenge). POST: inbound — verifica a
assinatura HMAC, deduplica por message_id (claim atômico), responde 200 e
agenda o processamento em background. Nenhuma regra de negócio aqui: o
BackgroundTask chama o mesmo `processar_mensagem` do canal simulado.
"""

import json
from typing import Callable

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.responses import PlainTextResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db, get_session_factory
from app.services.whatsapp_emissor import EmissorWhatsapp, get_emissor
from app.services.whatsapp_extrator import Extrator, get_criar_extrator
from app.services.whatsapp_payload import assinatura_valida, extrair_eventos
from app.services.whatsapp_service import processar_webhook

router = APIRouter()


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


@router.post("/webhook")
async def receber_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
    session_factory=Depends(get_session_factory),
    emissor: EmissorWhatsapp = Depends(get_emissor),
    criar_extrator: Callable[[], Extrator] = Depends(get_criar_extrator),
):
    raw = await request.body()
    if not assinatura_valida(raw, x_hub_signature_256, settings.WHATSAPP_APP_SECRET):
        raise HTTPException(status_code=403, detail="Assinatura inválida.")

    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        return Response(status_code=200)

    for ev in extrair_eventos(payload):
        novo = (
            await db.execute(
                text("SELECT whatsapp_registrar_mensagem(:m)"),
                {"m": ev.message_id},
            )
        ).scalar()
        if novo:
            background_tasks.add_task(
                processar_webhook,
                session_factory,
                criar_extrator,
                emissor,
                ev.telefone,
                ev.tipo,
                ev.texto,
            )
    await db.commit()  # torna o claim durável antes do ack e do background
    return Response(status_code=200)
