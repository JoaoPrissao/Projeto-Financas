"""2c (WPP-02): conta e categoria citadas na mensagem, pelo canal simulado.

Extrator falso e banco dedicado sob RLS. O extrator falso devolve a conta e a categoria
configuradas pelo teste; o que se prova aqui é a resolução, a ambiguidade e a gravação.
"""

import uuid
from types import SimpleNamespace

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

_HDR = {"X-Simulacao-Secret": "test-simulacao-secret"}
_TEL = "5511999990001"


async def _nova_conta(admin_engine, tenant_id, nome, ativo=True) -> uuid.UUID:
    async with admin_engine.begin() as c:
        return (await c.execute(text(
            "INSERT INTO contas (tenant_id, nome, tipo, ativo) "
            "VALUES (:t, :n, 'corrente', :a) RETURNING id"
        ), {"t": tenant_id, "n": nome, "a": ativo})).scalar()


async def _nova_categoria(admin_engine, tenant_id, nome, tipo="despesa") -> uuid.UUID:
    async with admin_engine.begin() as c:
        return (await c.execute(text(
            "INSERT INTO categorias (tenant_id, nome, tipo) VALUES (:t, :n, :tp) RETURNING id"
        ), {"t": tenant_id, "n": nome, "tp": tipo})).scalar()


async def _transacoes(admin_engine, tenant_id) -> list:
    async with admin_engine.connect() as c:
        return (await c.execute(text(
            "SELECT conta_id, categoria_id, valor FROM transacoes WHERE tenant_id = :t"
        ), {"t": tenant_id})).fetchall()


async def _pendencias(admin_engine, tenant_id) -> int:
    async with admin_engine.connect() as c:
        return (await c.execute(text(
            "SELECT count(*) FROM conversas_bot "
            "WHERE tenant_id = :t AND estado = 'aguardando_confirmacao'"
        ), {"t": tenant_id})).scalar()


@pytest_asyncio.fixture
async def bot(client, app_engine, usuario, admin_engine):
    """Canal simulado já pareado, com a conta padrão 'Carteira'.

    `falar(texto, conta=None, categoria=None)` devolve a resposta do bot; conta e
    categoria são o que o extrator falso "entendeu" da frase.
    """
    from app.core.database import get_session_factory
    from app.main import app
    from app.services.whatsapp_extrator import ExtratorFake, get_criar_extrator

    fabrica = async_sessionmaker(app_engine, expire_on_commit=False)
    app.dependency_overrides[get_session_factory] = lambda: fabrica
    escolha: dict = {"conta": None, "categoria": None}
    app.dependency_overrides[get_criar_extrator] = lambda: (
        lambda: ExtratorFake(**escolha)
    )

    padrao = await _nova_conta(admin_engine, usuario["tenant_id"], "Carteira")
    r = await client.post(
        "/api/v1/whatsapp/parear",
        json={"conta_padrao_id": str(padrao)},
        headers=usuario["headers"],
    )
    assert r.status_code == 201, r.text

    async def falar(texto, conta=None, categoria=None) -> str:
        escolha.update(conta=conta, categoria=categoria)
        resp = await client.post(
            "/api/v1/whatsapp/simulacao", json={"telefone": _TEL, "texto": texto}, headers=_HDR,
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["resposta"]

    assert "conectado" in (await falar(r.json()["codigo"])).lower()
    return SimpleNamespace(
        falar=falar, padrao=padrao, tenant_id=usuario["tenant_id"], client=client,
    )


async def test_whatsapp_conta_mencionada_na_pendencia_e_no_lancamento(bot, admin_engine):
    nubank = await _nova_conta(admin_engine, bot.tenant_id, "Nubank")

    resposta = await bot.falar("gastei 50 no mercado no nubank", conta="nubank")
    assert "conta Nubank" in resposta and "confirma" in resposta.lower()
    assert await _transacoes(admin_engine, bot.tenant_id) == []  # nada antes do "sim"

    assert "registrado" in (await bot.falar("sim")).lower()
    (linha,) = await _transacoes(admin_engine, bot.tenant_id)
    assert linha.conta_id == nubank
    assert linha.conta_id != bot.padrao


async def test_whatsapp_sem_mencao_usa_conta_padrao(bot, admin_engine):
    await _nova_conta(admin_engine, bot.tenant_id, "Nubank")

    resposta = await bot.falar("gastei 50 no mercado")
    assert "conta Carteira" in resposta

    await bot.falar("sim")
    (linha,) = await _transacoes(admin_engine, bot.tenant_id)
    assert linha.conta_id == bot.padrao


async def test_whatsapp_conta_ambigua_nao_grava_pendencia(bot, admin_engine):
    await _nova_conta(admin_engine, bot.tenant_id, "Itaú Corrente")
    await _nova_conta(admin_engine, bot.tenant_id, "Itaú Poupança")

    resposta = await bot.falar("gastei 50 no mercado no itau", conta="itau")
    assert "Itaú Corrente" in resposta and "Itaú Poupança" in resposta
    assert await _pendencias(admin_engine, bot.tenant_id) == 0

    assert "não entendi" in (await bot.falar("sim")).lower()
    assert await _transacoes(admin_engine, bot.tenant_id) == []


async def test_whatsapp_conta_inexistente_pede_esclarecimento(bot, admin_engine):
    await _nova_conta(admin_engine, bot.tenant_id, "Nubank")

    resposta = await bot.falar("gastei 50 no bradesco", conta="Bradesco")
    assert "Não achei a conta 'Bradesco'" in resposta
    assert "Carteira" in resposta and "Nubank" in resposta
    assert await _pendencias(admin_engine, bot.tenant_id) == 0
    assert await _transacoes(admin_engine, bot.tenant_id) == []


async def test_whatsapp_categoria_resolvida_e_gravada(bot, admin_engine):
    resposta = await bot.falar("gastei 50 no mercado", categoria="alimentacao")
    assert "Alimentação" in resposta

    await bot.falar("sim")
    (linha,) = await _transacoes(admin_engine, bot.tenant_id)
    async with admin_engine.connect() as c:
        nome = (await c.execute(
            text("SELECT nome FROM categorias WHERE id = :id"), {"id": linha.categoria_id},
        )).scalar()
    assert nome == "Alimentação"


async def test_whatsapp_categoria_ambigua_pede_esclarecimento(bot, admin_engine):
    await _nova_categoria(admin_engine, bot.tenant_id, "Pet Banho")
    await _nova_categoria(admin_engine, bot.tenant_id, "Pet Ração")

    resposta = await bot.falar("gastei 50 no pet", categoria="pet")
    assert "Pet Banho" in resposta and "Pet Ração" in resposta
    assert await _pendencias(admin_engine, bot.tenant_id) == 0


async def test_whatsapp_categoria_sem_correspondencia_fica_nula(bot, admin_engine):
    resposta = await bot.falar("gastei 50 no futebol", categoria="Esportes")
    assert "sem categoria" in resposta

    await bot.falar("sim")
    (linha,) = await _transacoes(admin_engine, bot.tenant_id)
    assert linha.categoria_id is None


async def test_whatsapp_conta_inativa_fora_do_contexto_e_da_resolucao(bot, admin_engine):
    from app.main import app
    from app.services.whatsapp_extrator import ExtratorFake, get_criar_extrator

    await _nova_conta(admin_engine, bot.tenant_id, "Nubank")
    await _nova_conta(admin_engine, bot.tenant_id, "Velha", ativo=False)

    class Espiao:
        contextos: list = []

        async def extrair(self, texto, contexto):
            self.contextos.append(contexto)
            return await ExtratorFake(conta="velha").extrair(texto, contexto)

    espiao = Espiao()
    app.dependency_overrides[get_criar_extrator] = lambda: (lambda: espiao)

    resposta = await bot.falar("gastei 50 na velha")
    (contexto,) = espiao.contextos
    assert sorted(c["nome"] for c in contexto.contas) == ["Carteira", "Nubank"]
    assert "Não achei a conta 'velha'" in resposta
    assert "Velha" not in resposta.split("Suas contas:")[1]
    assert await _pendencias(admin_engine, bot.tenant_id) == 0


async def test_whatsapp_confirmacao_revalida_conta(bot, admin_engine):
    await _nova_conta(admin_engine, bot.tenant_id, "Nubank")
    await bot.falar("gastei 50 no mercado no nubank", conta="nubank")

    async with admin_engine.begin() as c:
        await c.execute(text("UPDATE contas SET ativo = false WHERE nome = 'Nubank'"))

    resposta = await bot.falar("sim")
    assert "não está mais disponível" in resposta
    assert await _transacoes(admin_engine, bot.tenant_id) == []
    assert await _pendencias(admin_engine, bot.tenant_id) == 0


async def test_whatsapp_isolamento_de_conta_entre_tenants(bot, admin_engine):
    from app.core.security import verificar_token

    r = await bot.client.post(
        "/api/v1/auth/signup",
        json={"email": "outro@ex.com", "senha": "senha-forte-123", "nome": "Outro"},
    )
    assert r.status_code == 201, r.text
    outro_tenant = uuid.UUID(verificar_token(r.json()["access_token"])["tenant_id"])
    await _nova_conta(admin_engine, outro_tenant, "Banco Secreto")

    resposta = await bot.falar("gastei 50 no secreto", conta="secreto")
    assert "Não achei a conta 'secreto'" in resposta
    assert "Secreto" not in resposta.split("Suas contas:")[1]
    assert await _transacoes(admin_engine, bot.tenant_id) == []
    assert await _transacoes(admin_engine, outro_tenant) == []


async def test_whatsapp_pendencia_antiga_sem_conta_id_continua_valendo(bot, admin_engine):
    """Pendência gravada antes da 2c: sem conta_id nem categoria_id."""
    antiga = (
        '{"tipo": "despesa", "valor": "12.00", "descricao": "padaria", '
        '"categoria": "Alimentação", "data": "2026-07-16"}'
    )
    async with admin_engine.begin() as c:
        await c.execute(text(
            "INSERT INTO conversas_bot (tenant_id, telefone, estado, intencao, expira_em, updated_at) "
            "VALUES (:t, :tel, 'aguardando_confirmacao', CAST(:i AS jsonb), "
            "clock_timestamp() + interval '10 minutes', clock_timestamp() - interval '1 minute') "
            "ON CONFLICT (telefone) DO UPDATE SET estado = EXCLUDED.estado, "
            "intencao = EXCLUDED.intencao, expira_em = EXCLUDED.expira_em, "
            "updated_at = EXCLUDED.updated_at"
        ), {"t": bot.tenant_id, "tel": _TEL, "i": antiga})

    assert "registrado" in (await bot.falar("sim")).lower()
    (linha,) = await _transacoes(admin_engine, bot.tenant_id)
    assert linha.conta_id == bot.padrao
    assert linha.categoria_id is not None  # "Alimentação" casou pelo nome, como antes
