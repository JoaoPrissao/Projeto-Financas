"""Prazos de 24 h, tentativas com backoff, lease expirada, ordem e diagnóstico."""

import hashlib
import hmac
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import whatsapp_webhook
from app.core.config import settings
from app.core.database import get_db
from app.services.whatsapp_emissor import (
    PERMANENTE,
    REJEICAO_TEMPORARIA,
    EmissorFake,
    EmissorGraphApi,
    ResultadoEnvio,
)
from app.services.whatsapp_service import MSG_SO_TEXTO
from app.whatsapp_worker import enviar_uma_vez, processar_uma_vez

_CAUSA_RE = re.compile(r"^[a-z_]{1,64}$")
_CAUSAS_VALIDAS = frozenset({
    "janela_expirada",
    "tentativas_esgotadas",
    "tentativa_abandonada",
    "falha_pre_envio",
    "limite_taxa",
    "limite_par",
    "janela_encerrada",
    "autenticacao",
    "payload_invalido",
    "rejeicao_generica",
    "transporte_incerto",
    "prazo_esgotado",
    "resposta_incompleta",
    "redirecionamento",
    "servidor_ambiguo",
    "resposta_nao_reconhecida",
    "emissor_excecao",
    "aceite_sem_id",
    "origem_divergente",
    "configuracao",
    "vinculo_invalido",
    "lock_timeout",
})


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


async def _post_webhook(
    factory,
    telefone: str,
    message_id: str,
    *,
    tipo: str = "text",
    texto: str | None = "sim",
):
    async def sessao():
        async with factory() as db:
            yield db

    app = FastAPI()
    app.post("/api/v1/whatsapp/webhook")(whatsapp_webhook.receber_webhook_duravel)
    app.dependency_overrides[get_db] = sessao
    mensagem: dict[str, object] = {
        "from": telefone,
        "id": message_id,
        "type": tipo,
        "timestamp": str(int(datetime.now(timezone.utc).timestamp())),
    }
    if tipo == "text" and texto is not None:
        mensagem["text"] = {"body": texto}
    raw = json.dumps({"entry": [{"changes": [{"value": {
        "metadata": {"phone_number_id": "123456"},
        "messages": [mensagem],
    }}]}]}).encode()
    assinatura = hmac.new(settings.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        return await http.post(
            "/api/v1/whatsapp/webhook", content=raw,
            headers={"X-Hub-Signature-256": f"sha256={assinatura.hexdigest()}"},
        )


def _extrator_inesperado():
    pytest.fail("Este cenário não exige extrator")


async def _outbox(admin_engine, message_id: str):
    async with admin_engine.connect() as db:
        return (
            await db.execute(
                text(
                    "SELECT o.estado, o.causa, o.texto, o.id_externo, "
                    "o.numero_tentativas, o.disponivel_em, o.inicio_tentativa, "
                    "o.lease_ate, o.janela_ate, o.revisar_ate "
                    "FROM whatsapp_outbox o "
                    "JOIN whatsapp_inbox i ON i.id = o.inbox_id "
                    "WHERE i.message_id = :id"
                ),
                {"id": message_id},
            )
        ).one()


async def _semear_outbox(factory, telefone: str, message_id: str):
    assert (await _post_webhook(factory, telefone, message_id)).status_code == 200
    assert await processar_uma_vez(factory, _extrator_inesperado)


def _verificar_diagnostico_terminal(
    outbox, *, telefone: str, texto_resposta: str | None = None,
) -> None:
    assert outbox.estado in {"aceita", "falha", "incerta", "descartada"}
    assert outbox.texto is None
    if outbox.estado == "aceita":
        if outbox.causa is not None:
            assert _CAUSA_RE.fullmatch(outbox.causa)
            assert outbox.causa in _CAUSAS_VALIDAS
    else:
        assert outbox.causa is not None
        assert _CAUSA_RE.fullmatch(outbox.causa)
        assert outbox.causa in _CAUSAS_VALIDAS
    if outbox.causa is not None:
        assert telefone not in outbox.causa
        if texto_resposta:
            assert texto_resposta not in outbox.causa


@pytest.mark.parametrize("momento", ["antes", "no_instante", "depois"])
async def test_envio_prazos_tentativas_e_ordem_janela_24h(
    app_engine, admin_engine, confirmacao, momento,
):
    message_id = f"wamid.envio-janela-{momento}"
    factory = async_sessionmaker(app_engine)
    await _semear_outbox(factory, confirmacao, message_id)

    inicial = await _outbox(admin_engine, message_id)
    assert inicial.texto
    texto_resposta = inicial.texto

    if momento == "antes":
        instante = inicial.janela_ate - timedelta(seconds=1)
    elif momento == "no_instante":
        instante = inicial.janela_ate
    else:
        instante = inicial.janela_ate + timedelta(hours=1)

    emissor = EmissorFake()
    enviou = await enviar_uma_vez(
        factory, emissor, relogio=lambda: instante,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    outbox = await _outbox(admin_engine, message_id)

    if momento == "antes":
        assert enviou is True
        assert len(emissor.enviados) == 1
        assert 0 < emissor.prazos[0] <= 1.0
        assert emissor.prazos[0] == pytest.approx(1.0)
        assert outbox.estado == "aceita"
        assert outbox.id_externo
        assert outbox.texto is None
        _verificar_diagnostico_terminal(
            outbox, telefone=confirmacao, texto_resposta=texto_resposta,
        )
        return

    assert enviou is False
    assert emissor.enviados == []
    assert outbox.estado == "falha"
    assert outbox.causa == "janela_expirada"
    assert outbox.texto is None
    assert outbox.numero_tentativas == 0
    _verificar_diagnostico_terminal(
        outbox, telefone=confirmacao, texto_resposta=texto_resposta,
    )


async def test_envio_prazos_tentativas_e_ordem_quinta_tentativa(
    app_engine, admin_engine, confirmacao, caplog,
):
    message_id = "wamid.envio-quinta-tentativa"
    factory = async_sessionmaker(app_engine)
    await _semear_outbox(factory, confirmacao, message_id)

    inicial = await _outbox(admin_engine, message_id)
    assert inicial.texto
    texto_resposta = inicial.texto
    instante = inicial.disponivel_em + timedelta(seconds=5)
    assert instante + timedelta(minutes=5) < inicial.janela_ate

    emissor = EmissorFake(
        [ResultadoEnvio(REJEICAO_TEMPORARIA, "falha_pre_envio")] * 5,
    )

    with caplog.at_level(logging.WARNING):
        for tentativa, backoff_segundos in enumerate((2, 4, 8, 16), start=1):
            instante_da_chamada = instante
            assert await enviar_uma_vez(
                factory, emissor, relogio=lambda: instante_da_chamada,
                jitter=lambda: 0.0, origem_configurada="123456",
            )
            outbox = await _outbox(admin_engine, message_id)
            assert outbox.estado == "pendente"
            assert outbox.causa == "falha_pre_envio"
            assert outbox.numero_tentativas == tentativa
            assert outbox.texto == texto_resposta
            assert outbox.disponivel_em - instante_da_chamada == timedelta(
                seconds=backoff_segundos,
            )
            instante = outbox.disponivel_em

        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: instante,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        outbox = await _outbox(admin_engine, message_id)
        assert outbox.estado == "falha"
        assert outbox.causa == "tentativas_esgotadas"
        assert outbox.numero_tentativas == 5
        assert outbox.texto is None
        assert len(emissor.enviados) == 5
        _verificar_diagnostico_terminal(
            outbox, telefone=confirmacao, texto_resposta=texto_resposta,
        )

        assert not await enviar_uma_vez(
            factory, emissor, relogio=lambda: instante + timedelta(minutes=5),
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert len(emissor.enviados) == 5

    for registro in caplog.records:
        if registro.levelno >= logging.WARNING:
            mensagem = registro.getMessage()
            assert confirmacao not in mensagem
            assert texto_resposta not in mensagem


async def test_envio_prazos_tentativas_e_ordem_lease_expirada(
    app_engine, admin_engine, confirmacao,
):
    message_id = "wamid.envio-lease-expirada"
    factory = async_sessionmaker(app_engine)
    await _semear_outbox(factory, confirmacao, message_id)

    inicial = await _outbox(admin_engine, message_id)
    assert inicial.texto
    texto_resposta = inicial.texto
    agora = inicial.disponivel_em + timedelta(seconds=5)
    assert agora + timedelta(hours=2) < inicial.janela_ate

    async with app_engine.begin() as db:
        reserva = (
            await db.execute(
                text("SELECT * FROM public.whatsapp_iniciar_envio(30, 5, :agora)"),
                {"agora": agora},
            )
        ).one()
    assert reserva.numero_tentativas == 1

    emissor = EmissorFake()
    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: agora + timedelta(seconds=31),
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert emissor.enviados == []

    outbox = await _outbox(admin_engine, message_id)
    assert outbox.estado == "incerta"
    assert outbox.causa == "tentativa_abandonada"
    assert outbox.inicio_tentativa == agora
    assert outbox.revisar_ate is not None
    assert abs(
        (outbox.revisar_ate - (outbox.inicio_tentativa + timedelta(hours=24)))
        .total_seconds()
    ) < 1
    assert outbox.lease_ate is None
    assert outbox.texto is None
    _verificar_diagnostico_terminal(
        outbox, telefone=confirmacao, texto_resposta=texto_resposta,
    )

    nova_factory = async_sessionmaker(app_engine)
    assert not await enviar_uma_vez(
        nova_factory, emissor, relogio=lambda: agora + timedelta(hours=1),
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert emissor.enviados == []


async def test_envio_prazos_tentativas_e_ordem_backoff_e_outro_remetente(
    app_engine, admin_engine, confirmacao,
):
    tel_a = confirmacao
    tel_b = "5511912345678"
    id_a1 = "wamid.envio-ordem-a1"
    id_a2 = "wamid.envio-ordem-a2"
    id_b1 = "wamid.envio-ordem-b1"
    factory = async_sessionmaker(app_engine)

    assert (await _post_webhook(factory, tel_a, id_a1, tipo="text", texto="sim")).status_code == 200
    assert (await _post_webhook(factory, tel_a, id_a2, tipo="image", texto=None)).status_code == 200
    assert (await _post_webhook(factory, tel_b, id_b1, tipo="image", texto=None)).status_code == 200

    processadas = 0
    while await processar_uma_vez(factory, _extrator_inesperado):
        processadas += 1
    assert processadas == 3

    out_a1 = await _outbox(admin_engine, id_a1)
    out_a2 = await _outbox(admin_engine, id_a2)
    out_b1 = await _outbox(admin_engine, id_b1)
    assert out_a1.texto and out_a1.texto.startswith("Registrado ✓")
    assert out_a2.texto == MSG_SO_TEXTO
    assert out_b1.texto == MSG_SO_TEXTO
    texto_a1 = out_a1.texto

    instante = max(
        out_a1.disponivel_em, out_a2.disponivel_em, out_b1.disponivel_em,
    ) + timedelta(seconds=5)

    emissor = EmissorFake([ResultadoEnvio(REJEICAO_TEMPORARIA, "falha_pre_envio")])

    # 1. Cabeça de A (A1) sofre rejeição temporária e entra em backoff.
    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: instante,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert emissor.enviados == [(tel_a, texto_a1)]
    out_a1 = await _outbox(admin_engine, id_a1)
    assert out_a1.estado == "pendente"
    assert out_a1.causa == "falha_pre_envio"
    assert out_a1.disponivel_em == instante + timedelta(seconds=2)

    # 2. Antes do fim do backoff de A1, B1 é enviada e A2 permanece retida.
    antes_backoff = out_a1.disponivel_em - timedelta(seconds=1)
    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: antes_backoff,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert emissor.enviados == [(tel_a, texto_a1), (tel_b, MSG_SO_TEXTO)]
    out_b1 = await _outbox(admin_engine, id_b1)
    assert out_b1.estado == "aceita"
    _verificar_diagnostico_terminal(
        out_b1, telefone=tel_b, texto_resposta=MSG_SO_TEXTO,
    )
    out_a2 = await _outbox(admin_engine, id_a2)
    assert out_a2.estado == "pendente"

    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: antes_backoff,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert len(emissor.enviados) == 2

    # 3. Depois do backoff, A1 é enviada e aceita, liberando A2 logo em seguida.
    depois_backoff = out_a1.disponivel_em + timedelta(seconds=1)
    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: depois_backoff,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert emissor.enviados == [
        (tel_a, texto_a1),
        (tel_b, MSG_SO_TEXTO),
        (tel_a, texto_a1),
    ]
    out_a1 = await _outbox(admin_engine, id_a1)
    assert out_a1.estado == "aceita"
    _verificar_diagnostico_terminal(
        out_a1, telefone=tel_a, texto_resposta=texto_a1,
    )

    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: depois_backoff,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert emissor.enviados == [
        (tel_a, texto_a1),
        (tel_b, MSG_SO_TEXTO),
        (tel_a, texto_a1),
        (tel_a, MSG_SO_TEXTO),
    ]
    out_a2 = await _outbox(admin_engine, id_a2)
    assert out_a2.estado == "aceita"
    _verificar_diagnostico_terminal(
        out_a2, telefone=tel_a, texto_resposta=MSG_SO_TEXTO,
    )

    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: depois_backoff,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert len(emissor.enviados) == 4


async def test_envio_prazos_tentativas_e_ordem_falha_permanente_libera_remetente(
    app_engine, admin_engine, confirmacao,
):
    tel_a = confirmacao
    id_a1 = "wamid.envio-ordem-perm-a1"
    id_a2 = "wamid.envio-ordem-perm-a2"
    factory = async_sessionmaker(app_engine)

    assert (await _post_webhook(factory, tel_a, id_a1, tipo="text", texto="sim")).status_code == 200
    assert (await _post_webhook(factory, tel_a, id_a2, tipo="image", texto=None)).status_code == 200

    processadas = 0
    while await processar_uma_vez(factory, _extrator_inesperado):
        processadas += 1
    assert processadas == 2

    out_a1 = await _outbox(admin_engine, id_a1)
    out_a2 = await _outbox(admin_engine, id_a2)
    assert out_a1.texto and out_a1.texto.startswith("Registrado ✓")
    assert out_a2.texto == MSG_SO_TEXTO
    texto_a1 = out_a1.texto

    instante = max(out_a1.disponivel_em, out_a2.disponivel_em) + timedelta(seconds=5)
    emissor = EmissorFake([ResultadoEnvio(PERMANENTE, "autenticacao")])

    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: instante,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    out_a1 = await _outbox(admin_engine, id_a1)
    assert out_a1.estado == "falha"
    assert out_a1.causa == "autenticacao"
    _verificar_diagnostico_terminal(
        out_a1, telefone=tel_a, texto_resposta=texto_a1,
    )

    assert await enviar_uma_vez(
        factory, emissor, relogio=lambda: instante,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    out_a2 = await _outbox(admin_engine, id_a2)
    assert out_a2.estado == "aceita"
    _verificar_diagnostico_terminal(
        out_a2, telefone=tel_a, texto_resposta=MSG_SO_TEXTO,
    )
    assert emissor.enviados == [(tel_a, texto_a1), (tel_a, MSG_SO_TEXTO)]

    assert not await enviar_uma_vez(
        factory, emissor, relogio=lambda: instante,
        jitter=lambda: 0.0, origem_configurada="123456",
    )
    assert len(emissor.enviados) == 2


async def test_envio_prazos_tentativas_e_ordem_diagnostico_minimizado_em_logs(
    app_engine, admin_engine, confirmacao, caplog, monkeypatch,
):
    # O Alembic (alembic/env.py) chama fileConfig com disable_existing_loggers=True
    # na fixture de sessão, desabilitando loggers importados durante a coleta.
    monkeypatch.setattr(
        logging.getLogger("app.services.whatsapp_emissor"), "disabled", False,
    )
    id_a1 = "wamid.envio-log-aceita"
    id_a2 = "wamid.envio-log-falha"
    id_externo_sentinela = "wamid.externo-sentinela-999"
    factory = async_sessionmaker(app_engine)

    assert (await _post_webhook(factory, confirmacao, id_a1, tipo="text", texto="sim")).status_code == 200
    assert (await _post_webhook(factory, confirmacao, id_a2, tipo="image", texto=None)).status_code == 200

    processadas = 0
    while await processar_uma_vez(factory, _extrator_inesperado):
        processadas += 1
    assert processadas == 2

    out_a1 = await _outbox(admin_engine, id_a1)
    out_a2 = await _outbox(admin_engine, id_a2)
    assert out_a1.texto and out_a2.texto
    texto_a1 = out_a1.texto
    texto_a2 = out_a2.texto
    instante = max(out_a1.disponivel_em, out_a2.disponivel_em) + timedelta(seconds=5)

    chamadas = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal chamadas
        chamadas += 1
        if chamadas == 1:
            return httpx.Response(200, json={"messages": [{"id": id_externo_sentinela}]})
        return httpx.Response(
            401,
            json={
                "error": {
                    "code": 190,
                    "message": f"erro {confirmacao} {texto_a2} {id_externo_sentinela}",
                }
            },
        )

    emissor = EmissorGraphApi(
        token="token-teste",
        phone_number_id="123456",
        api_version="v22.0",
        transporte=httpx.MockTransport(handler),
        relogio=lambda: instante,
    )

    with caplog.at_level(logging.WARNING):
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: instante,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: instante,
            jitter=lambda: 0.0, origem_configurada="123456",
        )

    out_a1 = await _outbox(admin_engine, id_a1)
    out_a2 = await _outbox(admin_engine, id_a2)
    assert out_a1.estado == "aceita"
    assert out_a1.id_externo == id_externo_sentinela
    _verificar_diagnostico_terminal(
        out_a1, telefone=confirmacao, texto_resposta=texto_a1,
    )
    assert out_a2.estado == "falha"
    assert out_a2.causa == "autenticacao"
    _verificar_diagnostico_terminal(
        out_a2, telefone=confirmacao, texto_resposta=texto_a2,
    )

    registros_warning = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert registros_warning
    for sentinela in (confirmacao, texto_a1, texto_a2, id_externo_sentinela):
        assert sentinela not in caplog.text
        for registro in registros_warning:
            assert sentinela not in registro.getMessage()
