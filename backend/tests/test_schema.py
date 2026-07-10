"""Testes de presença do schema e do seed."""

import os

from alembic import command
from alembic.config import Config
from sqlalchemy import text


async def test_todas_as_tabelas_existem(admin_engine):
    esperado = {
        "tenants", "usuarios", "contas", "categorias", "parcelamentos",
        "recorrencias", "faturas", "transacoes", "orcamentos",
        "tags", "transacao_tags",
    }
    async with admin_engine.connect() as c:
        res = await c.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            )
        )
        tabelas = {r[0] for r in res}
    assert esperado.issubset(tabelas)


async def test_seed_categorias_globais(admin_engine):
    async with admin_engine.connect() as c:
        res = await c.execute(
            text("SELECT count(*) FROM categorias WHERE tenant_id IS NULL")
        )
        assert res.scalar() == 13


async def test_downgrade_upgrade_roundtrip_preserva_schema(admin_engine):
    """O downgrade() da migration (RLS/grants/seed escritos à mão) só era
    verificado manualmente até aqui — nunca pela suíte automatizada. Roda
    `downgrade(base)` + `upgrade(head)` de verdade e confere que o schema
    volta intacto (mesmas 9 tabelas, mesmo seed de 13 categorias globais).

    Roda por último no arquivo (e test_schema.py é coletado por último,
    depois de test_constraints.py e test_rls.py, ordem alfabética padrão do
    pytest) de propósito: downgrade(base) derruba TODAS as tabelas do banco
    de teste, então nenhum outro teste pode depender de estado criado antes
    dela. O `admin_engine` (fixture de função, ainda não usado neste teste
    até aqui) só abre conexão de fato depois do roundtrip, e a fixture
    autouse `_limpa_dados` roda como teardown depois do teste — como o
    upgrade(head) já re-executa o seed, o teardown encontra tabelas e dados
    normalmente.
    """
    cfg = Config(
        os.path.join(os.path.dirname(__file__), "..", "alembic.ini")
    )
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    esperado = {
        "tenants", "usuarios", "contas", "categorias", "parcelamentos",
        "recorrencias", "faturas", "transacoes", "orcamentos",
        "tags", "transacao_tags",
    }
    async with admin_engine.connect() as c:
        res = await c.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            )
        )
        tabelas = {r[0] for r in res}
        assert esperado.issubset(tabelas)

        res = await c.execute(
            text("SELECT count(*) FROM categorias WHERE tenant_id IS NULL")
        )
        assert res.scalar() == 13
