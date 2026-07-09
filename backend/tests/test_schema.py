"""Testes de presença do schema e do seed."""

from sqlalchemy import text


async def test_todas_as_tabelas_existem(admin_engine):
    esperado = {
        "tenants", "usuarios", "contas", "categorias", "parcelamentos",
        "recorrencias", "faturas", "transacoes", "orcamentos",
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
