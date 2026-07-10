"""Testes dos endpoints de leitura de negócio (categorias, contas, transações).

Cenário montado via `admin_engine` (bypassa RLS) para o tenant do usuário
autenticado; as asserções batem no que o endpoint devolve sob o role
`financas_app` (RLS ativa).
"""

import uuid

from sqlalchemy import text


async def _cria_tenant_avulso(admin_engine, nome="B"):
    """Tenant extra (sem usuário logado) para provar isolamento entre tenants."""
    tid = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, :n)"),
            {"t": tid, "n": nome},
        )
        await c.execute(
            text(
                "INSERT INTO contas (tenant_id, nome, tipo, saldo_inicial) "
                "VALUES (:t, 'Conta Alheia', 'corrente', 999)"
            ),
            {"t": tid},
        )
    return tid


async def _conta_com_transacoes(admin_engine, tenant_id):
    async with admin_engine.begin() as c:
        conta_id = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo, saldo_inicial) "
                    "VALUES (:t, 'Corrente', 'corrente', 100) RETURNING id"
                ),
                {"t": tenant_id},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO transacoes "
                "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                "VALUES "
                "(:t, :c, 'receita', 'entrada', 50, '2026-07-01', 'Salario'), "
                "(:t, :c, 'despesa', 'saida', 30, '2026-07-02', 'Mercado')"
            ),
            {"t": tenant_id, "c": conta_id},
        )
    return conta_id


# ─── Categorias ───────────────────────────────
async def test_categorias_lista_globais(client, usuario):
    resp = await client.get("/api/v1/categorias", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 13  # seed global
    assert all(c["global"] is True for c in body)


async def test_categorias_sem_token_retorna_401(client):
    resp = await client.get("/api/v1/categorias")
    assert resp.status_code == 401


# ─── Contas ───────────────────────────────────
async def test_contas_saldo_derivado(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    resp = await client.get("/api/v1/contas", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 1
    # 100 (inicial) + 50 (entrada) - 30 (saida) = 120
    assert body[0]["saldo"] == 120.0
    assert body[0]["nome"] == "Corrente"


async def test_contas_isola_por_tenant(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    await _cria_tenant_avulso(admin_engine)  # conta de outro tenant
    resp = await client.get("/api/v1/contas", headers=usuario["headers"])
    nomes = {c["nome"] for c in resp.json()}
    assert nomes == {"Corrente"}  # nunca "Conta Alheia"


# ─── Transações ───────────────────────────────
async def test_transacoes_lista_com_nomes(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    resp = await client.get("/api/v1/transacoes", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 2
    # mais recente primeiro (data DESC)
    assert body[0]["descricao"] == "Mercado"
    assert body[0]["conta"] == "Corrente"
    assert body[0]["tipo"] == "despesa"
    assert body[0]["valor"] == 30.0


async def test_transacoes_filtro_por_tipo(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    resp = await client.get(
        "/api/v1/transacoes?tipo=receita", headers=usuario["headers"]
    )
    body = resp.json()
    assert len(body) == 1
    assert body[0]["tipo"] == "receita"
    assert body[0]["descricao"] == "Salario"


async def test_transacoes_isola_por_tenant(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    outro = await _cria_tenant_avulso(admin_engine)
    async with admin_engine.begin() as c:
        conta_alheia = (
            await c.execute(
                text("SELECT id FROM contas WHERE tenant_id = :t"),
                {"t": outro},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO transacoes "
                "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                "VALUES (:t, :c, 'despesa', 'saida', 777, '2026-07-03', 'Alheia')"
            ),
            {"t": outro, "c": conta_alheia},
        )
    resp = await client.get("/api/v1/transacoes", headers=usuario["headers"])
    descricoes = {t["descricao"] for t in resp.json()}
    assert "Alheia" not in descricoes
    assert descricoes == {"Salario", "Mercado"}
