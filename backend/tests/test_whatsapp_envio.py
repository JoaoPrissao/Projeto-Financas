"""Envio da outbox durável: validação sob guarda, classificação e commit ambíguo."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v1 import whatsapp_webhook
from app.core.config import settings
from app.core.database import get_db
from app.services.whatsapp_emissor import (
    ACEITO,
    INCERTO,
    PERMANENTE,
    REJEICAO_TEMPORARIA,
    EmissorFake,
    ResultadoEnvio,
)
from app.whatsapp_worker import enviar_uma_vez, processar_uma_vez


@pytest_asyncio.fixture
async def confirmacao(admin_engine, usuario):
    tenant = usuario["tenant_id"]
    conta = uuid4()
    telefone = "5511987654321"
    async with admin_engine.begin() as db:
        await db.execute(
            text(
                "INSERT INTO contas (id, tenant_id, nome, tipo) "
                "VALUES (:id, :tenant, 'Teste WhatsApp', 'corrente')"
            ),
            {"id": conta, "tenant": tenant},
        )
        await db.execute(
            text(
                "INSERT INTO canais_whatsapp (tenant_id, conta_padrao_id, telefone) "
                "VALUES (:tenant, :conta, :telefone)"
            ),
            {"tenant": tenant, "conta": conta, "telefone": telefone},
        )
        await db.execute(
            text(
                "INSERT INTO conversas_bot (tenant_id, telefone, estado, intencao, expira_em, updated_at) "
                "VALUES (:tenant, :telefone, 'aguardando_confirmacao', "
                "CAST(:intencao AS jsonb), now() + interval '15 minutes', "
                "date_trunc('second', now()) - interval '1 second')"
            ),
            {
                "tenant": tenant,
                "telefone": telefone,
                "intencao": json.dumps({
                    "tipo": "despesa", "valor": "50.00", "descricao": "mercado",
                    "data": "2026-11-21", "categoria": None,
                }),
            },
        )
    return telefone


async def _post_confirmacao(factory, telefone, message_id):
    async def sessao():
        async with factory() as db:
            yield db

    app = FastAPI()
    app.post("/api/v1/whatsapp/webhook")(whatsapp_webhook.receber_webhook_duravel)
    app.dependency_overrides[get_db] = sessao
    raw = json.dumps({"entry": [{"changes": [{"value": {
        "metadata": {"phone_number_id": "123456"},
        "messages": [{
            "from": telefone, "id": message_id, "type": "text",
            "timestamp": str(int(datetime.now(timezone.utc).timestamp())),
            "text": {"body": "sim"},
        }],
    }}]}]}).encode()
    assinatura = hmac.new(settings.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        return await http.post(
            "/api/v1/whatsapp/webhook", content=raw,
            headers={"X-Hub-Signature-256": f"sha256={assinatura.hexdigest()}"},
        )


async def _estado(admin_engine, message_id):
    async with admin_engine.connect() as db:
        registro = (
            await db.execute(text(
                "SELECT i.estado AS inbox, o.estado AS outbox, o.id_externo "
                "FROM mensagens_whatsapp_processadas m "
                "JOIN whatsapp_inbox i ON i.message_id = m.message_id "
                "LEFT JOIN whatsapp_outbox o ON o.inbox_id = i.id "
                "WHERE m.message_id = :id"
            ), {"id": message_id})
        ).one()
        lancamentos = await db.scalar(text("SELECT count(*) FROM transacoes"))
        pendencia = await db.scalar(text("SELECT estado FROM conversas_bot"))
    return registro, lancamentos, pendencia


def _extrator_inesperado():
    pytest.fail("Confirmar uma intenção válida não exige extrator")


async def _outbox(admin_engine, message_id):
    async with admin_engine.connect() as db:
        return (
            await db.execute(
                text(
                    "SELECT o.estado, o.causa, o.texto, o.id_externo, "
                    "o.numero_tentativas, o.disponivel_em, o.janela_ate, o.revisar_ate "
                    "FROM whatsapp_outbox o "
                    "JOIN whatsapp_inbox i ON i.id = o.inbox_id "
                    "WHERE i.message_id = :id"
                ),
                {"id": message_id},
            )
        ).one()


async def _semear_outbox(factory, telefone, message_id):
    assert (await _post_confirmacao(factory, telefone, message_id)).status_code == 200
    assert await processar_uma_vez(factory, _extrator_inesperado)
    return datetime.now(timezone.utc) + timedelta(seconds=5)


@pytest.mark.parametrize(
    "cenario",
    [
        "aceito",
        "rejeicao_temporaria_retry_after",
        "falha_pre_envio",
        "permanente",
        "incerto_transporte",
        "incerto_excecao",
        "aceite_sem_id",
        "origem_divergente",
        "origem_ausente",
    ],
)
async def test_envio_retry_perm_e_incerto(app_engine, admin_engine, confirmacao, cenario):
    message_id = f"wamid.envio-{cenario}"
    factory = async_sessionmaker(app_engine)
    agora = await _semear_outbox(factory, confirmacao, message_id)

    if cenario == "aceito":
        emissor = EmissorFake()
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "aceita"
        assert outbox.id_externo
        assert outbox.texto is None
        assert len(emissor.enviados) == 1
        assert 0 < emissor.prazos[0] <= 10
        assert not await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert len(emissor.enviados) == 1
        return

    if cenario == "rejeicao_temporaria_retry_after":
        emissor = EmissorFake([
            ResultadoEnvio(
                REJEICAO_TEMPORARIA, "limite_taxa", retry_after=timedelta(seconds=120),
            ),
        ])
        _, transacoes_antes, _ = await _estado(admin_engine, message_id)
        assert transacoes_antes == 1

        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "pendente"
        assert outbox.numero_tentativas == 1
        assert outbox.texto
        assert outbox.disponivel_em >= agora + timedelta(seconds=120)
        assert len(emissor.enviados) == 1

        antes = outbox.disponivel_em - timedelta(seconds=1)
        assert not await enviar_uma_vez(
            factory, emissor, relogio=lambda: antes,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert len(emissor.enviados) == 1

        depois = outbox.disponivel_em + timedelta(seconds=1)
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: depois,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "aceita"
        assert outbox.id_externo
        assert outbox.texto is None
        assert outbox.numero_tentativas == 2
        assert len(emissor.enviados) == 2

        _, transacoes_depois, _ = await _estado(admin_engine, message_id)
        assert transacoes_depois == transacoes_antes == 1
        return

    if cenario == "falha_pre_envio":
        emissor = EmissorFake([
            ResultadoEnvio(REJEICAO_TEMPORARIA, "falha_pre_envio"),
        ])
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "pendente"
        assert outbox.causa == "falha_pre_envio"
        assert outbox.numero_tentativas == 1
        assert outbox.texto
        assert outbox.disponivel_em == agora + timedelta(seconds=2)
        assert len(emissor.enviados) == 1

        assert not await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora + timedelta(seconds=1),
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert len(emissor.enviados) == 1

        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora + timedelta(seconds=2),
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "aceita"
        assert len(emissor.enviados) == 2
        return

    if cenario == "permanente":
        emissor = EmissorFake([ResultadoEnvio(PERMANENTE, "autenticacao")])
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "falha"
        assert outbox.causa == "autenticacao"
        assert outbox.texto is None
        assert len(emissor.enviados) == 1

        assert not await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora + timedelta(minutes=5),
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert len(emissor.enviados) == 1
        return

    if cenario in ("incerto_transporte", "incerto_excecao", "aceite_sem_id"):
        if cenario == "incerto_transporte":
            roteiro = [ResultadoEnvio(INCERTO, "transporte_incerto")]
            causa_esperada = "transporte_incerto"
        elif cenario == "incerto_excecao":
            roteiro = [RuntimeError("queda")]
            causa_esperada = "emissor_excecao"
        else:
            roteiro = [ResultadoEnvio(ACEITO, "aceito", id_externo=None)]
            causa_esperada = "aceite_sem_id"

        emissor = EmissorFake(roteiro)
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: agora,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "incerta"
        assert outbox.causa == causa_esperada
        assert outbox.revisar_ate is not None
        assert outbox.texto is None
        assert len(emissor.enviados) == 1

        nova_factory = async_sessionmaker(app_engine)
        assert not await enviar_uma_vez(
            nova_factory, emissor, relogio=lambda: agora + timedelta(hours=1),
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert len(emissor.enviados) == 1
        return

    origem, causa_esperada = (
        ("999", "origem_divergente")
        if cenario == "origem_divergente"
        else ("", "configuracao")
    )
    emissor = EmissorFake()
    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: agora,
        jitter=lambda: 0.0, origem_configurada=origem,
    )
    outbox = await _outbox(admin_engine, message_id)
    assert outbox.estado == "falha"
    assert outbox.causa == causa_esperada
    assert outbox.texto is None
    assert len(emissor.enviados) == 0

    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: agora,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert len(emissor.enviados) == 0


async def test_envio_confirma_commit_ambiguo(app_engine, admin_engine, confirmacao):
    message_id = "wamid.envio-commit-ambiguo"
    factory = async_sessionmaker(app_engine)
    agora = await _semear_outbox(factory, confirmacao, message_id)

    commits = 0

    class SessaoComAckPerdido(AsyncSession):
        async def commit(self):
            nonlocal commits
            await super().commit()
            commits += 1
            if commits == 2:
                raise ConnectionError("commit confirmado pelo banco sem retorno")

    nova_factory = async_sessionmaker(app_engine, class_=SessaoComAckPerdido)
    emissor = EmissorFake()
    assert await enviar_uma_vez(
        nova_factory, emissor, relogio=lambda: agora,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert commits == 2
    outbox = await _outbox(admin_engine, message_id)
    assert outbox.estado == "aceita"
    assert outbox.id_externo
    assert outbox.texto is None
    assert len(emissor.enviados) == 1

    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: agora,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert len(emissor.enviados) == 1
