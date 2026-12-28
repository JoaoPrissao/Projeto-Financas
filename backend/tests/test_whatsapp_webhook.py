"""Webhook real montado na aplicação normal: GET, assinatura HMAC e fluxo durável.

O POST só admite o evento na fila e confirma (ACK) depois do commit. Quem
processa e envia é o worker, aqui exercitado por unidades com adapters falsos.
"""

import hashlib
import hmac
import json
import time
import uuid

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.whatsapp_emissor import EmissorFake
from app.services.whatsapp_extrator import ExtratorFake
from app.whatsapp_worker import enviar_uma_vez, processar_uma_vez

_TEL = "5511990001122"
_ORIGEM = "123456"  # WHATSAPP_PHONE_NUMBER_ID fixado no conftest
_SECRET = "test-app-secret"  # igual ao default do conftest


def _assinar(corpo: bytes) -> str:
    return "sha256=" + hmac.new(_SECRET.encode(), corpo, hashlib.sha256).hexdigest()


def _payload(texto, mid, telefone=_TEL, tipo="text"):
    msg = {
        "from": telefone, "id": mid, "type": tipo,
        "timestamp": str(int(time.time())),
    }
    if tipo == "text":
        msg["text"] = {"body": texto}
    return {"entry": [{"changes": [{"value": {
        "metadata": {"phone_number_id": _ORIGEM},
        "messages": [msg],
    }}]}]}


def _requisicao(corpo_json) -> dict:
    corpo = json.dumps(corpo_json).encode()
    return {
        "content": corpo,
        "headers": {
            "X-Hub-Signature-256": _assinar(corpo),
            "Content-Type": "application/json",
        },
    }


async def _cria_conta(admin_engine, tenant_id) -> uuid.UUID:
    async with admin_engine.begin() as c:
        return (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'Carteira', 'corrente') RETURNING id"
                ),
                {"t": tenant_id},
            )
        ).scalar()


@pytest_asyncio.fixture
async def webhook_ctx(client, app_engine, usuario, admin_engine):
    """client + um telefone já pareado ao tenant do usuário + a fábrica de
    sessões, o emissor e o extrator falsos que o worker usaria."""
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO canais_whatsapp "
                "(tenant_id, telefone, conta_padrao_id, ativo) "
                "VALUES (:t, :tel, :conta, true)"
            ),
            {"t": usuario["tenant_id"], "tel": _TEL, "conta": conta_id},
        )

    class Ctx:
        pass

    ctx = Ctx()
    ctx.client = client
    ctx.emissor = EmissorFake()
    ctx.extracoes = 0
    ctx.fabrica = async_sessionmaker(app_engine, expire_on_commit=False)

    def criar_extrator():
        ctx.extracoes += 1
        return ExtratorFake()

    async def drenar():
        """Roda o worker até a fila ficar vazia, como o laço faria."""
        for _ in range(10):
            fez = await processar_uma_vez(ctx.fabrica, criar_extrator)
            fez = await enviar_uma_vez(
                ctx.fabrica, ctx.emissor, origem_configurada=_ORIGEM
            ) or fez
            if not fez:
                return

    ctx.drenar = drenar
    yield ctx


def test_rota_publicada_usa_o_handler_duravel():
    from app.api.v1.whatsapp_webhook import receber_webhook_duravel
    from app.main import app

    posts = [
        r for r in app.routes
        if getattr(r, "path", None) == "/api/v1/whatsapp/webhook"
        and "POST" in getattr(r, "methods", ())
    ]
    assert [r.endpoint for r in posts] == [receber_webhook_duravel]


async def test_get_verificacao_devolve_challenge(client):
    r = await client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-verify-token",
            "hub.challenge": "12345",
        },
    )
    assert r.status_code == 200
    assert r.text == "12345"


async def test_get_verificacao_token_errado_403(client):
    r = await client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "errado",
            "hub.challenge": "12345",
        },
    )
    assert r.status_code == 403


async def test_post_assinatura_invalida_403(webhook_ctx):
    corpo = json.dumps(_payload("gastei 50 no mercado", "wamid.1")).encode()
    r = await webhook_ctx.client.post(
        "/api/v1/whatsapp/webhook",
        content=corpo,
        headers={"X-Hub-Signature-256": "sha256=deadbeef",
                 "Content-Type": "application/json"},
    )
    assert r.status_code == 403


async def test_post_texto_confirma_so_depois_do_worker(webhook_ctx, admin_engine):
    ctx = webhook_ctx
    r = await ctx.client.post(
        "/api/v1/whatsapp/webhook", **_requisicao(_payload("gastei 50 no mercado", "wamid.2"))
    )
    assert r.status_code == 200

    # ACK sem custo: nenhuma chamada ao LLM nem ao emissor dentro da requisição.
    assert ctx.extracoes == 0
    assert ctx.emissor.enviados == []
    async with admin_engine.connect() as db:
        assert await db.scalar(text(
            "SELECT estado FROM whatsapp_inbox WHERE message_id = 'wamid.2'"
        )) == "pendente"

    await ctx.drenar()

    assert len(ctx.emissor.enviados) == 1
    destino, resposta = ctx.emissor.enviados[0]
    assert destino == _TEL
    assert "confirma" in resposta.lower()


async def test_post_dedupe_ignora_reentrega(webhook_ctx):
    ctx = webhook_ctx
    requisicao = _requisicao(_payload("gastei 50 no mercado", "wamid.3"))
    r1 = await ctx.client.post("/api/v1/whatsapp/webhook", **requisicao)
    await ctx.drenar()
    r2 = await ctx.client.post("/api/v1/whatsapp/webhook", **requisicao)
    await ctx.drenar()
    assert r1.status_code == 200 and r2.status_code == 200
    # mesmo message_id duas vezes -> processado só uma
    assert len(ctx.emissor.enviados) == 1


async def test_post_nao_texto_orienta(webhook_ctx):
    ctx = webhook_ctx
    r = await ctx.client.post(
        "/api/v1/whatsapp/webhook", **_requisicao(_payload(None, "wamid.4", tipo="audio"))
    )
    assert r.status_code == 200
    await ctx.drenar()
    assert len(ctx.emissor.enviados) == 1
    assert "só entendo texto" in ctx.emissor.enviados[0][1].lower()
    assert ctx.extracoes == 0
