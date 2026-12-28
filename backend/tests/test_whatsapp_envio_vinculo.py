"""Envio serializado com despareamento, geração do vínculo e timeout de lock."""

import asyncio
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
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import whatsapp_webhook
from app.core.config import settings
from app.core.database import get_db
from app.services.whatsapp_emissor import ACEITO, EmissorFake, ResultadoEnvio
from app.whatsapp_worker import PoliticaEnvio, enviar_uma_vez, processar_uma_vez


class EmissorComBarreira:
    def __init__(self, ao_enviar=None):
        self.enviados, self.prazos = [], []
        self.no_post = asyncio.Event()
        self.liberar = asyncio.Event()
        self.ao_enviar = ao_enviar  # corotina opcional chamada dentro do POST

    async def enviar(self, telefone, texto, *, prazo_segundos=10.0):
        self.enviados.append((telefone, texto))
        self.prazos.append(prazo_segundos)
        self.no_post.set()
        if self.ao_enviar:
            await self.ao_enviar()
        await self.liberar.wait()
        return ResultadoEnvio(ACEITO, "aceito", id_externo="wamid.fake-barreira")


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


@pytest.mark.parametrize("mutacao", ["desativar", "trocar_conta", "deletar_canal"])
async def test_envio_geracao_aba_e_despareamento_serializado(
    app_engine, admin_engine, usuario, confirmacao, mutacao,
):
    message_id = f"wamid.envio-serializado-{mutacao}"
    factory = async_sessionmaker(app_engine)
    agora = await _semear_outbox(factory, confirmacao, message_id)

    outra_conta = None
    if mutacao == "trocar_conta":
        outra_conta = uuid4()
        async with admin_engine.begin() as db:
            await db.execute(
                text(
                    "INSERT INTO contas (id, tenant_id, nome, tipo) "
                    "VALUES (:id, :tenant, 'Segunda Conta', 'corrente')"
                ),
                {"id": outra_conta, "tenant": usuario["tenant_id"]},
            )

    async with admin_engine.connect() as db:
        geracao_antes = await db.scalar(
            text("SELECT geracao FROM canais_whatsapp WHERE telefone = :tel"),
            {"tel": confirmacao},
        )

    async def executar_mutacao():
        async with admin_engine.begin() as db:
            if mutacao == "desativar":
                await db.execute(
                    text("UPDATE canais_whatsapp SET ativo = false WHERE telefone = :tel"),
                    {"tel": confirmacao},
                )
            elif mutacao == "trocar_conta":
                await db.execute(
                    text(
                        "UPDATE canais_whatsapp SET conta_padrao_id = :outra "
                        "WHERE telefone = :tel"
                    ),
                    {"outra": outra_conta, "tel": confirmacao},
                )
            else:
                await db.execute(
                    text("DELETE FROM canais_whatsapp WHERE telefone = :tel"),
                    {"tel": confirmacao},
                )

    emissor = EmissorComBarreira()
    tarefa_envio = asyncio.create_task(
        enviar_uma_vez(
            factory, emissor, relogio=lambda: agora,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
    )
    tarefa_mutacao = None
    try:
        await asyncio.wait_for(emissor.no_post.wait(), 10)
        tarefa_mutacao = asyncio.create_task(executar_mutacao())
        await asyncio.sleep(1)
        assert not tarefa_mutacao.done()

        async with admin_engine.connect() as db:
            assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 1
    finally:
        emissor.liberar.set()

    enviou = await asyncio.wait_for(tarefa_envio, 15)
    assert enviou is True
    await asyncio.wait_for(tarefa_mutacao, 15)

    outbox = await _outbox(admin_engine, message_id)
    assert outbox.estado == "aceita"
    assert outbox.id_externo == "wamid.fake-barreira"
    assert outbox.texto is None

    async with admin_engine.connect() as db:
        canal = (
            await db.execute(
                text(
                    "SELECT ativo, conta_padrao_id, geracao "
                    "FROM canais_whatsapp WHERE telefone = :tel"
                ),
                {"tel": confirmacao},
            )
        ).one_or_none()

    if mutacao == "desativar":
        assert canal is not None
        assert canal.ativo is False
        assert canal.geracao != geracao_antes
    elif mutacao == "trocar_conta":
        assert canal is not None
        assert canal.conta_padrao_id == outra_conta
        assert canal.geracao != geracao_antes
    else:
        assert canal is None

    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: agora,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert len(emissor.enviados) == 1


@pytest.mark.parametrize("cenario", ["a_b_a", "cascata_conta"])
async def test_envio_vinculo_trocado_antes_do_post_descarta(
    app_engine, admin_engine, usuario, confirmacao, cenario,
):
    message_id = f"wamid.envio-vinculo-{cenario}"
    factory = async_sessionmaker(app_engine)
    agora = await _semear_outbox(factory, confirmacao, message_id)

    async with admin_engine.connect() as db:
        canal_antes = (
            await db.execute(
                text(
                    "SELECT id, conta_padrao_id, geracao "
                    "FROM canais_whatsapp WHERE telefone = :tel"
                ),
                {"tel": confirmacao},
            )
        ).one()

    if cenario == "a_b_a":
        outra_conta = uuid4()
        async with admin_engine.begin() as db:
            await db.execute(
                text(
                    "INSERT INTO contas (id, tenant_id, nome, tipo) "
                    "VALUES (:id, :tenant, 'Conta Alternativa', 'corrente')"
                ),
                {"id": outra_conta, "tenant": usuario["tenant_id"]},
            )
        async with admin_engine.begin() as db:
            await db.execute(
                text(
                    "UPDATE canais_whatsapp SET conta_padrao_id = :outra "
                    "WHERE id = :id"
                ),
                {"outra": outra_conta, "id": canal_antes.id},
            )
        async with admin_engine.begin() as db:
            await db.execute(
                text(
                    "UPDATE canais_whatsapp SET conta_padrao_id = :original "
                    "WHERE id = :id"
                ),
                {"original": canal_antes.conta_padrao_id, "id": canal_antes.id},
            )
        async with admin_engine.connect() as db:
            canal_depois = (
                await db.execute(
                    text(
                        "SELECT conta_padrao_id, ativo, geracao "
                        "FROM canais_whatsapp WHERE id = :id"
                    ),
                    {"id": canal_antes.id},
                )
            ).one()
        assert canal_depois.conta_padrao_id == canal_antes.conta_padrao_id
        assert canal_depois.ativo is True
        assert canal_depois.geracao != canal_antes.geracao
    else:
        async with admin_engine.begin() as db:
            await db.execute(
                text("DELETE FROM contas WHERE id = :conta"),
                {"conta": canal_antes.conta_padrao_id},
            )
        async with admin_engine.connect() as db:
            assert (
                await db.scalar(
                    text("SELECT count(*) FROM canais_whatsapp WHERE telefone = :tel"),
                    {"tel": confirmacao},
                )
                == 0
            )

    emissor = EmissorFake()
    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: agora,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    outbox = await _outbox(admin_engine, message_id)
    assert outbox.estado == "descartada"
    assert outbox.causa == "vinculo_invalido"
    assert outbox.texto is None
    assert emissor.enviados == []

    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: agora,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert emissor.enviados == []


async def test_envio_lock_timeout_reagenda_sem_post(
    app_engine, admin_engine, confirmacao,
):
    message_id = "wamid.envio-lock-timeout"
    factory = async_sessionmaker(app_engine)
    agora = await _semear_outbox(factory, confirmacao, message_id)
    emissor = EmissorFake()

    async with admin_engine.begin() as guarda:
        await guarda.execute(
            text("SELECT public.whatsapp_travar_telefone(:telefone)"),
            {"telefone": confirmacao},
        )
        assert await enviar_uma_vez(
            factory, emissor,
            politica=PoliticaEnvio(espera_locks_segundos=1),
            relogio=lambda: agora,
            jitter=lambda: 0.0,
            origem_configurada="123456",
        )

    assert emissor.enviados == []
    outbox = await _outbox(admin_engine, message_id)
    assert outbox.estado == "pendente"
    assert outbox.causa == "lock_timeout"
    assert outbox.numero_tentativas == 1
    assert outbox.texto
    assert outbox.disponivel_em == agora + timedelta(seconds=2)

    depois = agora + timedelta(seconds=2)
    assert await enviar_uma_vez(
        factory, emissor,
        politica=PoliticaEnvio(espera_locks_segundos=1),
        relogio=lambda: depois,
        jitter=lambda: 0.0,
        origem_configurada="123456",
    )
    outbox = await _outbox(admin_engine, message_id)
    assert outbox.estado == "aceita"
    assert outbox.id_externo
    assert outbox.texto is None
    assert outbox.numero_tentativas == 2
    assert len(emissor.enviados) == 1
