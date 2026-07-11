"""Testes de RLS: um tenant nunca enxerga (nem escreve) dados de outro."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError


async def _seed_dois_tenants(admin_engine):
    a, b = uuid.uuid4(), uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:a,'A'),(:b,'B')"),
            {"a": a, "b": b},
        )
        for tid, nome in [(a, "Conta A"), (b, "Conta B")]:
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, :n, 'corrente')"
                ),
                {"t": tid, "n": nome},
            )
    return a, b


async def test_app_so_ve_seu_proprio_tenant(admin_engine, app_engine):
    a, b = await _seed_dois_tenants(admin_engine)
    async with app_engine.connect() as c:
        await c.execute(text(f"SET app.current_tenant = '{a}'"))
        res = await c.execute(text("SELECT tenant_id FROM contas"))
        linhas = res.fetchall()
    assert len(linhas) == 1
    assert linhas[0][0] == a


async def test_categorias_globais_visiveis_a_todos(admin_engine, app_engine):
    a, _ = await _seed_dois_tenants(admin_engine)
    async with app_engine.connect() as c:
        await c.execute(text(f"SET app.current_tenant = '{a}'"))
        res = await c.execute(
            text("SELECT count(*) FROM categorias WHERE tenant_id IS NULL")
        )
        assert res.scalar() == 13


async def test_sem_tenant_setado_nao_ve_nada(admin_engine, app_engine):
    await _seed_dois_tenants(admin_engine)
    async with app_engine.connect() as c:
        res = await c.execute(text("SELECT count(*) FROM contas"))
        assert res.scalar() == 0


async def test_app_nao_escreve_em_tenant_alheio(admin_engine, app_engine):
    """WITH CHECK da policy tenant_isolation: tenant A não insere linha com
    tenant_id = B, mesmo B sendo um tenant real (FK satisfeita) — só a RLS
    bloqueia."""
    a, b = await _seed_dois_tenants(admin_engine)
    with pytest.raises(ProgrammingError):
        async with app_engine.begin() as c:
            await c.execute(text(f"SET app.current_tenant = '{a}'"))
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'Invasora', 'corrente')"
                ),
                {"t": b},
            )


async def test_app_nao_escreve_transacao_em_tenant_alheio(admin_engine, app_engine):
    """Mesma policy tenant_isolation, agora em `transacoes` (tabela nova que
    passa a receber escrita via API nesta fase): tenant A não insere uma
    transação com tenant_id = B, mesmo com conta_id válida de B (FK
    satisfeita) — só o WITH CHECK bloqueia."""
    a, b = await _seed_dois_tenants(admin_engine)
    async with admin_engine.begin() as c:
        conta_b = (
            await c.execute(
                text("SELECT id FROM contas WHERE tenant_id = :t"), {"t": b}
            )
        ).scalar()
    with pytest.raises(ProgrammingError):
        async with app_engine.begin() as c:
            await c.execute(text(f"SET app.current_tenant = '{a}'"))
            await c.execute(
                text(
                    "INSERT INTO transacoes "
                    "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                    "VALUES (:t, :c, 'despesa', 'saida', 10, '2026-07-10', 'Invasora')"
                ),
                {"t": b, "c": conta_b},
            )


async def test_app_nao_cria_categoria_global(admin_engine, app_engine):
    """WITH CHECK da policy categorias_escrita: tenant_id = GUC é exigido, e
    NULL nunca é igual ao GUC — tenant A não consegue criar categoria global
    (tenant_id NULL), mesmo a coluna permitindo NULL a nível de CHECK/coluna."""
    a, _ = await _seed_dois_tenants(admin_engine)
    with pytest.raises(ProgrammingError):
        async with app_engine.begin() as c:
            await c.execute(text(f"SET app.current_tenant = '{a}'"))
            await c.execute(
                text(
                    "INSERT INTO categorias (tenant_id, nome, tipo) "
                    "VALUES (NULL, 'Global Falsa', 'despesa')"
                )
            )


async def test_tags_isola_por_tenant(admin_engine, app_engine):
    a, b = await _seed_dois_tenants(admin_engine)
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO tags (tenant_id, nome) "
                "VALUES (:a, 'viagem'), (:b, 'trabalho')"
            ),
            {"a": a, "b": b},
        )
    async with app_engine.connect() as c:
        await c.execute(text(f"SET app.current_tenant = '{a}'"))
        res = await c.execute(text("SELECT nome FROM tags"))
        nomes = {r[0] for r in res}
    assert nomes == {"viagem"}


async def test_app_nao_escreve_tag_em_tenant_alheio(admin_engine, app_engine):
    a, b = await _seed_dois_tenants(admin_engine)
    with pytest.raises(ProgrammingError):
        async with app_engine.begin() as c:
            await c.execute(text(f"SET app.current_tenant = '{a}'"))
            await c.execute(
                text("INSERT INTO tags (tenant_id, nome) VALUES (:t, 'invasora')"),
                {"t": b},
            )
