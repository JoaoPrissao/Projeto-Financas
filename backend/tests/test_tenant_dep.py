"""Testes da fundação de tenant: `aplicar_tenant` isola por tenant e, por usar
`SET LOCAL` (via set_config is_local=true), NÃO vaza entre transações que
compartilham a mesma conexão do pool.
"""

import uuid

from sqlalchemy import text

from app.core.deps import aplicar_tenant


async def _cria_tenant_com_conta(admin_engine, nome):
    tid = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, :n)"),
            {"t": tid, "n": nome},
        )
        await c.execute(
            text(
                "INSERT INTO contas (tenant_id, nome, tipo) "
                "VALUES (:t, :n, 'corrente')"
            ),
            {"t": tid, "n": f"Conta {nome}"},
        )
    return tid


async def test_aplicar_tenant_isola_por_tenant(admin_engine, app_engine):
    a = await _cria_tenant_com_conta(admin_engine, "A")
    await _cria_tenant_com_conta(admin_engine, "B")
    async with app_engine.connect() as conn:
        async with conn.begin():
            await aplicar_tenant(conn, a)
            res = await conn.execute(text("SELECT tenant_id FROM contas"))
            linhas = res.fetchall()
    assert len(linhas) == 1
    assert linhas[0][0] == a


async def test_set_local_nao_vaza_entre_transacoes(admin_engine, app_engine):
    """SET LOCAL é transaction-scoped: depois da transação que setou o tenant, a
    próxima transação na MESMA conexão do pool volta a fail-closed. Prova que não
    usamos SET (session-scoped), que vazaria cross-tenant no pool."""
    a = await _cria_tenant_com_conta(admin_engine, "A")
    async with app_engine.connect() as conn:
        async with conn.begin():
            await aplicar_tenant(conn, a)
            r1 = await conn.execute(text("SELECT count(*) FROM contas"))
            assert r1.scalar() == 1
        # Mesma conexão física, nova transação, sem re-setar o tenant.
        async with conn.begin():
            r2 = await conn.execute(text("SELECT count(*) FROM contas"))
            assert r2.scalar() == 0
