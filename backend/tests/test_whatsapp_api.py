"""Fluxo completo do bot pelo canal simulado (Extrator fake injetado)."""

import asyncio
import uuid

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

_HDR_SIM = {"X-Simulacao-Secret": "test-simulacao-secret"}
_TEL = "5511999990000"


@pytest_asyncio.fixture
async def client_simulacao(client, app_engine):
    """As duas transações do simulador usam o banco dedicado sob RLS."""
    from app.core.database import get_session_factory
    from app.main import app

    fabrica = async_sessionmaker(app_engine, expire_on_commit=False)
    app.dependency_overrides[get_session_factory] = lambda: fabrica
    return client


@pytest_asyncio.fixture
async def client_bot(client_simulacao):
    """Client da simulação com extrator fake injetado."""
    from app.main import app
    from app.services.whatsapp_extrator import ExtratorFake, get_criar_extrator

    app.dependency_overrides[get_criar_extrator] = lambda: (lambda: ExtratorFake())
    yield client_simulacao
    # o fixture `client` limpa todos os overrides no teardown dele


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


async def _parear(client_bot, usuario, conta_id) -> str:
    r = await client_bot.post(
        "/api/v1/whatsapp/parear",
        json={"conta_padrao_id": str(conta_id)},
        headers=usuario["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["codigo"]


async def test_parear_exige_autenticacao(client_bot):
    r = await client_bot.post(
        "/api/v1/whatsapp/parear", json={"conta_padrao_id": str(uuid.uuid4())}
    )
    assert r.status_code == 401


async def test_parear_conta_de_outro_tenant_404(client_bot, usuario):
    r = await client_bot.post(
        "/api/v1/whatsapp/parear",
        json={"conta_padrao_id": str(uuid.uuid4())},
        headers=usuario["headers"],
    )
    assert r.status_code == 404


async def test_simulacao_sem_segredo_401(client_bot):
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao", json={"telefone": _TEL, "texto": "oi"}
    )
    assert r.status_code == 401


async def test_fluxo_completo_grava_transacao(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)

    # 1) telefone ainda não vinculado: envia o código -> conecta
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    assert r.status_code == 200, r.text
    assert "conectado" in r.json()["resposta"].lower()

    # 2) mensagem de gasto -> pede confirmação
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "gastei 50 no mercado"},
        headers=_HDR_SIM,
    )
    assert "confirma" in r.json()["resposta"].lower()

    # 3) confirma -> grava
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "sim"},
        headers=_HDR_SIM,
    )
    assert "registrado" in r.json()["resposta"].lower()

    async with admin_engine.connect() as c:
        n = (
            await c.execute(
                text(
                    "SELECT count(*) FROM transacoes "
                    "WHERE tenant_id = :t AND tipo = 'despesa' AND valor = 50"
                ),
                {"t": usuario["tenant_id"]},
            )
        ).scalar()
    assert n == 1


async def test_negacao_descarta(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "gastei 50 no mercado"},
        headers=_HDR_SIM,
    )
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "não"},
        headers=_HDR_SIM,
    )
    assert "descart" in r.json()["resposta"].lower()

    async with admin_engine.connect() as c:
        n = (
            await c.execute(
                text("SELECT count(*) FROM transacoes WHERE tenant_id = :t"),
                {"t": usuario["tenant_id"]},
            )
        ).scalar()
    assert n == 0


async def test_mensagem_nao_entendida_orienta(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "bom dia"},
        headers=_HDR_SIM,
    )
    assert "não entendi" in r.json()["resposta"].lower()


async def test_simulacao_bloqueada_em_producao(client_bot, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AMBIENTE", "prod")
    r = await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": "oi"},
        headers=_HDR_SIM,
    )
    assert r.status_code == 404


async def test_status_e_despareamento(client_bot, usuario, admin_engine):
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    codigo = await _parear(client_bot, usuario, conta_id)
    await client_bot.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": _TEL, "texto": codigo},
        headers=_HDR_SIM,
    )
    r = await client_bot.get("/api/v1/whatsapp/canal", headers=usuario["headers"])
    assert r.status_code == 200 and r.json()["conectado"] is True

    r = await client_bot.delete("/api/v1/whatsapp/canal", headers=usuario["headers"])
    assert r.status_code == 204

    r = await client_bot.get("/api/v1/whatsapp/canal", headers=usuario["headers"])
    assert r.json()["conectado"] is False


async def test_onboarding_funciona_sem_openai_key(
    client_simulacao, usuario, admin_engine, monkeypatch
):
    """Consumir o código de pareamento não deve instanciar o extrator, então
    funciona mesmo sem OPENAI_API_KEY (regressão do acoplamento FU-1b-b)."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    conta_id = await _cria_conta(admin_engine, usuario["tenant_id"])
    r = await client_simulacao.post(
        "/api/v1/whatsapp/parear",
        json={"conta_padrao_id": str(conta_id)},
        headers=usuario["headers"],
    )
    codigo = r.json()["codigo"]

    r = await client_simulacao.post(
        "/api/v1/whatsapp/simulacao",
        json={"telefone": "5511977770000", "texto": codigo},
        headers=_HDR_SIM,
    )
    assert r.status_code == 200, r.text
    assert "conectado" in r.json()["resposta"].lower()


async def test_whatsapp_rls_e_simulacao_coordenada(
    client_bot, usuario, admin_engine, app_engine, monkeypatch,
):
    from app.core.config import settings
    from app.core.deps import aplicar_tenant
    from app.services.whatsapp_emissor import EmissorGraphApi

    async def envio_inesperado(*args):
        raise AssertionError("A simulação não deve acionar o emissor")

    monkeypatch.setattr(EmissorGraphApi, "enviar", envio_inesperado)
    outro = uuid.uuid4()
    async with admin_engine.begin() as db:
        await db.execute(text("INSERT INTO tenants (id, nome) VALUES (:id, 'Outro')"), {"id": outro})
    conta_propria = await _cria_conta(admin_engine, usuario["tenant_id"])
    conta_alheia = await _cria_conta(admin_engine, outro)
    recusado = await client_bot.post(
        "/api/v1/whatsapp/parear", headers=usuario["headers"],
        json={"conta_padrao_id": str(conta_alheia)},
    )
    assert recusado.status_code == 404
    codigo = await _parear(client_bot, usuario, conta_propria)

    async def simular(mensagem, headers=_HDR_SIM):
        return await client_bot.post(
            "/api/v1/whatsapp/simulacao", headers=headers,
            json={"telefone": _TEL, "texto": mensagem},
        )

    await simular(codigo)
    assert "confirma" in (await simular("gastei 0,01")).json()["resposta"].lower()
    assert (await simular("sim", {})).status_code == 401
    with monkeypatch.context() as config:
        config.setattr(settings, "AMBIENTE", "prod")
        assert (await simular("sim")).status_code == 404

    async with app_engine.connect() as db:
        assert await db.scalar(text(
            "SELECT to_regprocedure('public.whatsapp_travar_telefone(text)') IS NOT NULL"
        )), "Simulação e vinculação devem compartilhar a guarda do telefone"

    barreira = asyncio.Barrier(2)

    async def confirmar():
        await barreira.wait()
        return await simular("sim")

    respostas = await asyncio.wait_for(asyncio.gather(confirmar(), confirmar()), timeout=10)
    assert all(resp.status_code == 200 for resp in respostas)
    assert sum("registrado" in resp.json()["resposta"].lower() for resp in respostas) == 1
    async with admin_engine.connect() as db:
        assert (await db.execute(text(
            "SELECT tenant_id, conta_id FROM transacoes"
        ))).all() == [(usuario["tenant_id"], conta_propria)]

    async with app_engine.connect() as db:
        await aplicar_tenant(db, usuario["tenant_id"])
        assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 1
        await db.commit()
    async with app_engine.connect() as db:
        assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 0
        await aplicar_tenant(db, outro)
        assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 0
