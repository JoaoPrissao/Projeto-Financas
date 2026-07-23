"""Webhook real: verificação GET, assinatura HMAC, dedupe, fluxo e não-texto.

O BackgroundTask roda dentro do ASGITransport (após a resposta), então os
efeitos (emissor fake, transação gravada) são observáveis após o POST.
"""

import hashlib
import hmac
import json
import uuid

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

_TEL = "5511990001122"
_SECRET = "test-app-secret"  # igual ao default do conftest


def _assinar(corpo: bytes) -> str:
    return "sha256=" + hmac.new(_SECRET.encode(), corpo, hashlib.sha256).hexdigest()


def _payload(texto, mid, telefone=_TEL, tipo="text"):
    msg = {"from": telefone, "id": mid, "type": tipo}
    if tipo == "text":
        msg["text"] = {"body": texto}
    return {"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}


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
    """client + overrides do webhook (session factory de teste, emissor fake,
    extrator fake) + um telefone já pareado ao tenant do usuário."""
    from app.main import app
    from app.core.database import get_session_factory
    from app.services.whatsapp_emissor import EmissorFake, get_emissor
    from app.services.whatsapp_extrator import ExtratorFake, get_criar_extrator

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

    emissor = EmissorFake()
    test_sessionmaker = async_sessionmaker(app_engine, expire_on_commit=False)
    app.dependency_overrides[get_session_factory] = lambda: test_sessionmaker
    app.dependency_overrides[get_emissor] = lambda: emissor
    app.dependency_overrides[get_criar_extrator] = lambda: (lambda: ExtratorFake())
    yield client, emissor, usuario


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
    client, _, _ = webhook_ctx
    corpo = json.dumps(_payload("gastei 50 no mercado", "wamid.1")).encode()
    r = await client.post(
        "/api/v1/whatsapp/webhook",
        content=corpo,
        headers={"X-Hub-Signature-256": "sha256=deadbeef",
                 "Content-Type": "application/json"},
    )
    assert r.status_code == 403


async def test_post_texto_processa_e_responde(webhook_ctx, admin_engine):
    client, emissor, usuario = webhook_ctx
    corpo = json.dumps(_payload("gastei 50 no mercado", "wamid.2")).encode()
    r = await client.post(
        "/api/v1/whatsapp/webhook",
        content=corpo,
        headers={"X-Hub-Signature-256": _assinar(corpo),
                 "Content-Type": "application/json"},
    )
    assert r.status_code == 200
    # o fake registrou uma resposta de confirmação ao número
    assert len(emissor.enviados) == 1
    destino, resposta = emissor.enviados[0]
    assert destino == _TEL
    assert "confirma" in resposta.lower()


async def test_post_dedupe_ignora_reentrega(webhook_ctx):
    client, emissor, _ = webhook_ctx
    corpo = json.dumps(_payload("gastei 50 no mercado", "wamid.3")).encode()
    headers = {"X-Hub-Signature-256": _assinar(corpo),
               "Content-Type": "application/json"}
    r1 = await client.post("/api/v1/whatsapp/webhook", content=corpo, headers=headers)
    r2 = await client.post("/api/v1/whatsapp/webhook", content=corpo, headers=headers)
    assert r1.status_code == 200 and r2.status_code == 200
    # mesmo message_id duas vezes -> processado só uma
    assert len(emissor.enviados) == 1


async def test_post_nao_texto_orienta(webhook_ctx):
    client, emissor, _ = webhook_ctx
    corpo = json.dumps(_payload(None, "wamid.4", tipo="audio")).encode()
    r = await client.post(
        "/api/v1/whatsapp/webhook",
        content=corpo,
        headers={"X-Hub-Signature-256": _assinar(corpo),
                 "Content-Type": "application/json"},
    )
    assert r.status_code == 200
    assert len(emissor.enviados) == 1
    assert "só entendo texto" in emissor.enviados[0][1].lower()
