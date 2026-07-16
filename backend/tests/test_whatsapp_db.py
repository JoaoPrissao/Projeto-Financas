"""Migration do WhatsApp: tabelas com RLS + funções SECURITY DEFINER."""

import uuid

from sqlalchemy import text


async def test_tabelas_existem(admin_engine):
    async with admin_engine.connect() as c:
        nomes = (
            await c.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema='public' AND table_name = ANY(:n)"
                ),
                {"n": ["canais_whatsapp", "codigos_pareamento", "conversas_bot"]},
            )
        ).scalars().all()
    assert set(nomes) == {"canais_whatsapp", "codigos_pareamento", "conversas_bot"}


async def test_rls_ativa_nas_tabelas(admin_engine):
    async with admin_engine.connect() as c:
        rows = (
            await c.execute(
                text(
                    "SELECT relname FROM pg_class "
                    "WHERE relrowsecurity AND relname = ANY(:n)"
                ),
                {"n": ["canais_whatsapp", "codigos_pareamento", "conversas_bot"]},
            )
        ).scalars().all()
    assert set(rows) == {"canais_whatsapp", "codigos_pareamento", "conversas_bot"}


async def test_telefone_unico_global(admin_engine):
    """Dois canais com o mesmo telefone violam a UNIQUE, mesmo em tenants distintos."""
    t1, t2 = uuid.uuid4(), uuid.uuid4()
    async with admin_engine.begin() as c:
        for t in (t1, t2):
            await c.execute(
                text("INSERT INTO tenants (id, nome) VALUES (:t, 'X')"), {"t": t}
            )
        conta1 = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'C', 'corrente') RETURNING id"
                ),
                {"t": t1},
            )
        ).scalar()
        conta2 = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'C', 'corrente') RETURNING id"
                ),
                {"t": t2},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO canais_whatsapp (tenant_id, telefone, conta_padrao_id) "
                "VALUES (:t, '5511999990000', :c)"
            ),
            {"t": t1, "c": conta1},
        )
    import pytest

    with pytest.raises(Exception):  # UniqueViolation encapsulada
        async with admin_engine.begin() as c:
            await c.execute(
                text(
                    "INSERT INTO canais_whatsapp (tenant_id, telefone, conta_padrao_id) "
                    "VALUES (:t, '5511999990000', :c)"
                ),
                {"t": t2, "c": conta2},
            )


async def test_consumir_codigo_vincula_e_e_single_use(admin_engine, app_engine):
    """A função (SECURITY DEFINER, chamável pelo role da app) consome um código
    válido, cria o vínculo e não consome de novo."""
    tid = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'X')"), {"t": tid}
        )
        uid = (
            await c.execute(
                text(
                    "INSERT INTO usuarios (tenant_id, email, senha_hash, nome, papel) "
                    "VALUES (:t, 'a@b.com', 'h', 'A', 'dono') RETURNING id"
                ),
                {"t": tid},
            )
        ).scalar()
        conta = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'C', 'corrente') RETURNING id"
                ),
                {"t": tid},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO codigos_pareamento "
                "(tenant_id, usuario_id, conta_padrao_id, codigo, expira_em) "
                "VALUES (:t, :u, :c, '123456', now() + interval '10 minutes')"
            ),
            {"t": tid, "u": uid, "c": conta},
        )

    # Chamada pelo role restrito financas_app (tem GRANT EXECUTE).
    async with app_engine.begin() as c:
        vinculado = (
            await c.execute(
                text("SELECT tenant_id FROM whatsapp_consumir_codigo('123456', '5511888880000')")
            )
        ).scalar()
        assert vinculado == tid
        # Segunda vez: código já usado -> 0 linhas.
        de_novo = (
            await c.execute(
                text("SELECT tenant_id FROM whatsapp_consumir_codigo('123456', '5511888880000')")
            )
        ).fetchone()
        assert de_novo is None

    async with admin_engine.connect() as c:
        canal = (
            await c.execute(
                text(
                    "SELECT tenant_id, conta_padrao_id, ativo FROM canais_whatsapp "
                    "WHERE telefone = '5511888880000'"
                )
            )
        ).fetchone()
    assert canal.tenant_id == tid
    assert canal.conta_padrao_id == conta
    assert canal.ativo is True
