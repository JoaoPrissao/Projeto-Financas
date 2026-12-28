"""Migration do WhatsApp: tabelas com RLS + funções SECURITY DEFINER."""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker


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


async def test_whatsapp_vinculo_geracao_aba_e_conversa_legada(admin_engine, app_engine):
    from app.services.whatsapp_extrator import ExtratorFake
    from app.services.whatsapp_service import processar_mensagem

    a, b = uuid.uuid4(), uuid.uuid4()
    conta_a, conta_b, outra_conta_a = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    telefone = "5511988877711"
    async with admin_engine.begin() as db:
        usuarios = {}
        for tenant in (a, b):
            await db.execute(text("INSERT INTO tenants (id, nome) VALUES (:id, 'Teste')"), {"id": tenant})
            usuarios[tenant] = await db.scalar(text(
                "INSERT INTO usuarios (tenant_id, email, senha_hash, nome, papel) "
                "VALUES (:tenant, :email, 'teste', 'Teste', 'dono') RETURNING id"
            ), {"tenant": tenant, "email": f"{tenant}@example.test"})
        for tenant, conta in ((a, conta_a), (b, conta_b), (a, outra_conta_a)):
            await db.execute(text(
                "INSERT INTO contas (id, tenant_id, nome, tipo) "
                "VALUES (:id, :tenant, :nome, 'corrente')"
            ), {"id": conta, "tenant": tenant, "nome": f"Teste {str(conta)[:8]}"})
        for codigo, tenant, conta in (
            ("111101", a, conta_a), ("111102", b, conta_b),
            ("111103", a, conta_a), ("111104", a, conta_a),
        ):
            await db.execute(text(
                "INSERT INTO codigos_pareamento "
                "(tenant_id, usuario_id, conta_padrao_id, codigo, expira_em) "
                "VALUES (:tenant, :usuario, :conta, :codigo, now() + interval '10 minutes')"
            ), {"tenant": tenant, "usuario": usuarios[tenant], "conta": conta, "codigo": codigo})

    async def vincular(codigo, tenant):
        async with app_engine.begin() as db:
            assert await db.scalar(text(
                "SELECT tenant_id FROM whatsapp_consumir_codigo(:codigo, :telefone)"
            ), {"codigo": codigo, "telefone": telefone}) == tenant
        return await consultar_canal()

    async def consultar_canal():
        async with admin_engine.connect() as db:
            return (await db.execute(text(
                "SELECT id, geracao FROM canais_whatsapp WHERE telefone = :telefone"
            ), {"telefone": telefone})).one()

    async def confirmar_sem_herdar_pendencia():
        async with admin_engine.connect() as db:
            assert await db.scalar(text(
                "SELECT count(*) FROM conversas_bot WHERE telefone = :telefone"
            ), {"telefone": telefone}) == 0
            assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 0

    inicio = await vincular("111101", a)
    async with admin_engine.begin() as db:
        await db.execute(text(
            "INSERT INTO conversas_bot (tenant_id, telefone, estado, intencao, expira_em) "
            "VALUES (:tenant, :telefone, 'aguardando_confirmacao', "
            "CAST(:intencao AS jsonb), now() + interval '15 minutes')"
        ), {"tenant": a, "telefone": telefone, "intencao": '{"tipo":"despesa","valor":"0.01"}'})
        await db.execute(text(
            "UPDATE canais_whatsapp SET updated_at = clock_timestamp() WHERE id = :id"
        ), {"id": inicio.id})
        assert await db.scalar(text("SELECT count(*) FROM conversas_bot")) == 1

    no_b = await vincular("111102", b)
    assert no_b.id == inicio.id
    assert no_b.geracao != inicio.geracao
    await confirmar_sem_herdar_pendencia()
    fabrica = async_sessionmaker(app_engine)
    async with fabrica.begin() as db:
        resposta = await processar_mensagem(db, ExtratorFake, telefone, "gastei 19,99 no mercado")
        assert "confirma" in resposta.lower()
    async with admin_engine.connect() as db:
        assert await db.scalar(text("SELECT tenant_id FROM conversas_bot")) == b

    volta = await vincular("111103", a)
    assert volta.id == inicio.id
    assert len({volta.geracao, inicio.geracao, no_b.geracao}) == 3
    await confirmar_sem_herdar_pendencia()
    geracoes = {inicio.geracao, no_b.geracao, volta.geracao}
    for sql, dados in (
        ("UPDATE canais_whatsapp SET conta_padrao_id = :conta WHERE id = :id", {"conta": outra_conta_a}),
        ("UPDATE canais_whatsapp SET ativo = false WHERE id = :id", {}),
        ("UPDATE canais_whatsapp SET ativo = true WHERE id = :id", {}),
    ):
        async with admin_engine.begin() as db:
            await db.execute(text(sql), {**dados, "id": volta.id})
        atual = await consultar_canal()
        assert atual.id == volta.id
        assert atual.geracao not in geracoes
        geracoes.add(atual.geracao)

    async with fabrica.begin() as db:
        await processar_mensagem(db, ExtratorFake, telefone, "gastei 0,01")
    async with admin_engine.begin() as db:
        await db.execute(text("DELETE FROM contas WHERE id = :id"), {"id": outra_conta_a})
    await confirmar_sem_herdar_pendencia()
    recriado = await vincular("111104", a)
    assert recriado.id != inicio.id
    assert recriado.geracao not in geracoes
