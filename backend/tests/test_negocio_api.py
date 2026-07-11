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


async def test_criar_conta_corrente_sucesso(client, usuario):
    resp = await client.post(
        "/api/v1/contas",
        json={"nome": "Poupança Nova", "tipo": "poupanca", "saldo_inicial": 150},
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["nome"] == "Poupança Nova"
    assert body["tipo"] == "poupanca"
    assert body["saldo"] == 150.0  # sem transacoes ainda -> saldo == saldo_inicial
    assert body["limite"] is None
    assert body["ativo"] is True


async def test_criar_conta_aparece_no_get(client, usuario):
    await client.post(
        "/api/v1/contas",
        json={"nome": "Carteira", "tipo": "carteira"},
        headers=usuario["headers"],
    )
    resp = await client.get("/api/v1/contas", headers=usuario["headers"])
    nomes = {c["nome"] for c in resp.json()}
    assert "Carteira" in nomes


async def test_criar_conta_cartao_credito_sucesso(client, usuario):
    resp = await client.post(
        "/api/v1/contas",
        json={
            "nome": "Nubank",
            "tipo": "cartao_credito",
            "limite": 5000,
            "dia_fechamento": 10,
            "dia_vencimento": 17,
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["limite"] == 5000.0
    assert body["dia_fechamento"] == 10
    assert body["dia_vencimento"] == 17


async def test_criar_conta_cartao_sem_campos_obrigatorios_retorna_422(
    client, usuario
):
    resp = await client.post(
        "/api/v1/contas",
        json={"nome": "Nubank", "tipo": "cartao_credito"},
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_conta_corrente_com_campo_de_cartao_retorna_422(
    client, usuario
):
    resp = await client.post(
        "/api/v1/contas",
        json={"nome": "Corrente", "tipo": "corrente", "limite": 1000},
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_conta_dia_fechamento_fora_do_intervalo_retorna_422(
    client, usuario
):
    resp = await client.post(
        "/api/v1/contas",
        json={
            "nome": "Nubank", "tipo": "cartao_credito", "limite": 1000,
            "dia_fechamento": 30, "dia_vencimento": 10,
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_conta_sem_token_retorna_401(client):
    resp = await client.post(
        "/api/v1/contas", json={"nome": "X", "tipo": "corrente"}
    )
    assert resp.status_code == 401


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


# ─── Criação de transações (POST) ─────────────
async def _cria_conta(admin_engine, tenant_id, nome="Corrente"):
    async with admin_engine.begin() as c:
        conta_id = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo, saldo_inicial) "
                    "VALUES (:t, :n, 'corrente', 100) RETURNING id"
                ),
                {"t": tenant_id, "n": nome},
            )
        ).scalar()
    return conta_id


async def test_criar_transacao_despesa_deriva_sentido_saida(
    client, usuario, admin_engine
):
    await _cria_conta(admin_engine, usuario["tenant_id"])
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa",
            "descricao": "Mercado",
            "valor": 45.5,
            "data": "2026-07-10",
            "conta": "Corrente",
            "categoria": "Alimentação",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["tipo"] == "despesa"
    assert body["valor"] == 45.5
    assert body["conta"] == "Corrente"
    assert body["categoria"] == "Alimentação"

    async with admin_engine.begin() as c:
        sentido = (
            await c.execute(
                text("SELECT sentido FROM transacoes WHERE descricao = 'Mercado'")
            )
        ).scalar()
    assert sentido == "saida"


async def test_criar_transacao_receita_deriva_sentido_entrada(
    client, usuario, admin_engine
):
    await _cria_conta(admin_engine, usuario["tenant_id"])
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "receita",
            "descricao": "Salario",
            "valor": 3000,
            "data": "2026-07-05",
            "conta": "Corrente",
            "categoria": "Salário",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    async with admin_engine.begin() as c:
        sentido = (
            await c.execute(
                text("SELECT sentido FROM transacoes WHERE descricao = 'Salario'")
            )
        ).scalar()
    assert sentido == "entrada"


async def test_criar_transacao_sem_categoria(client, usuario, admin_engine):
    await _cria_conta(admin_engine, usuario["tenant_id"])
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa",
            "descricao": "Diversos",
            "valor": 10,
            "data": "2026-07-05",
            "conta": "Corrente",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["categoria"] is None


async def test_criar_transacao_conta_inexistente_retorna_404(client, usuario):
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa",
            "descricao": "Mercado",
            "valor": 10,
            "data": "2026-07-05",
            "conta": "Nao Existe",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_criar_transacao_categoria_inexistente_retorna_404(
    client, usuario, admin_engine
):
    await _cria_conta(admin_engine, usuario["tenant_id"])
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa",
            "descricao": "Mercado",
            "valor": 10,
            "data": "2026-07-05",
            "conta": "Corrente",
            "categoria": "Categoria Fantasma",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_criar_transacao_valor_zero_retorna_422(client, usuario, admin_engine):
    await _cria_conta(admin_engine, usuario["tenant_id"])
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa",
            "descricao": "Mercado",
            "valor": 0,
            "data": "2026-07-05",
            "conta": "Corrente",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_transacao_nao_alcanca_conta_de_outro_tenant(
    client, usuario, admin_engine
):
    """A conta é resolvida pelo nome sob RLS: sem tenant setado corretamente,
    o nome de uma conta alheia simplesmente não é encontrado (404), nunca
    vazando nem permitindo escrita cruzada."""
    outro = await _cria_tenant_avulso(admin_engine)  # cria "Conta Alheia"
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa",
            "descricao": "Invasao",
            "valor": 10,
            "data": "2026-07-05",
            "conta": "Conta Alheia",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


# ─── Atualização/remoção de transações (PUT/DELETE) ───
async def _cria_transacao(admin_engine, tenant_id, conta_id, categoria_id=None, **kw):
    from datetime import date as _date

    dados = {
        "tipo": "despesa",
        "sentido": "saida",
        "valor": 50,
        "data": _date(2026, 7, 5),
        "descricao": "Original",
        **kw,
    }
    async with admin_engine.begin() as c:
        tid = (
            await c.execute(
                text(
                    "INSERT INTO transacoes "
                    "(tenant_id, conta_id, categoria_id, tipo, sentido, valor, data, descricao) "
                    "VALUES (:t, :c, :cat, :tipo, :sentido, :valor, :data, :desc) "
                    "RETURNING id"
                ),
                {
                    "t": tenant_id, "c": conta_id, "cat": categoria_id,
                    "tipo": dados["tipo"], "sentido": dados["sentido"],
                    "valor": dados["valor"], "data": dados["data"],
                    "desc": dados["descricao"],
                },
            )
        ).scalar()
    return tid


async def test_atualizar_transacao_sucesso(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    tid = await _cria_transacao(admin_engine, usuario["tenant_id"], conta)
    resp = await client.put(
        f"/api/v1/transacoes/{tid}",
        json={
            "tipo": "receita",
            "descricao": "Editada",
            "valor": 999.99,
            "data": "2026-07-06",
            "conta": "Corrente",
            "categoria": "Salário",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["tipo"] == "receita"
    assert body["descricao"] == "Editada"
    assert body["valor"] == 999.99
    assert body["categoria"] == "Salário"

    async with admin_engine.begin() as c:
        sentido = (
            await c.execute(text("SELECT sentido FROM transacoes WHERE id = :id"), {"id": tid})
        ).scalar()
    assert sentido == "entrada"


async def test_atualizar_transacao_remove_categoria(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    tid = await _cria_transacao(admin_engine, usuario["tenant_id"], conta)
    async with admin_engine.begin() as c:
        cat_id = (
            await c.execute(
                text("SELECT id FROM categorias WHERE nome = 'Alimentação' AND tipo = 'despesa'")
            )
        ).scalar()
        await c.execute(
            text("UPDATE transacoes SET categoria_id = :cat WHERE id = :id"),
            {"cat": cat_id, "id": tid},
        )
    resp = await client.put(
        f"/api/v1/transacoes/{tid}",
        json={
            "tipo": "despesa",
            "descricao": "Sem categoria agora",
            "valor": 10,
            "data": "2026-07-06",
            "conta": "Corrente",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["categoria"] is None


async def test_atualizar_transacao_inexistente_retorna_404(client, usuario):
    fake_id = uuid.uuid4()
    resp = await client.put(
        f"/api/v1/transacoes/{fake_id}",
        json={
            "tipo": "despesa", "descricao": "X", "valor": 10,
            "data": "2026-07-06", "conta": "Corrente",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_atualizar_transacao_de_outro_tenant_retorna_404(
    client, usuario, admin_engine
):
    outro = await _cria_tenant_avulso(admin_engine)
    async with admin_engine.begin() as c:
        conta_alheia = (
            await c.execute(text("SELECT id FROM contas WHERE tenant_id = :t"), {"t": outro})
        ).scalar()
    tid = await _cria_transacao(admin_engine, outro, conta_alheia)
    resp = await client.put(
        f"/api/v1/transacoes/{tid}",
        json={
            "tipo": "despesa", "descricao": "Invasao", "valor": 10,
            "data": "2026-07-06", "conta": "Conta Alheia",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_atualizar_transacao_valor_invalido_retorna_422(
    client, usuario, admin_engine
):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    tid = await _cria_transacao(admin_engine, usuario["tenant_id"], conta)
    resp = await client.put(
        f"/api/v1/transacoes/{tid}",
        json={
            "tipo": "despesa", "descricao": "X", "valor": 0,
            "data": "2026-07-06", "conta": "Corrente",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_deletar_transacao_sucesso(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    tid = await _cria_transacao(admin_engine, usuario["tenant_id"], conta)
    resp = await client.delete(f"/api/v1/transacoes/{tid}", headers=usuario["headers"])
    assert resp.status_code == 204

    async with admin_engine.begin() as c:
        restante = (
            await c.execute(text("SELECT count(*) FROM transacoes WHERE id = :id"), {"id": tid})
        ).scalar()
    assert restante == 0


async def test_deletar_transacao_inexistente_retorna_404(client, usuario):
    resp = await client.delete(
        f"/api/v1/transacoes/{uuid.uuid4()}", headers=usuario["headers"]
    )
    assert resp.status_code == 404


async def test_deletar_transacao_de_outro_tenant_retorna_404(
    client, usuario, admin_engine
):
    outro = await _cria_tenant_avulso(admin_engine)
    async with admin_engine.begin() as c:
        conta_alheia = (
            await c.execute(text("SELECT id FROM contas WHERE tenant_id = :t"), {"t": outro})
        ).scalar()
    tid = await _cria_transacao(admin_engine, outro, conta_alheia)
    resp = await client.delete(f"/api/v1/transacoes/{tid}", headers=usuario["headers"])
    assert resp.status_code == 404

    async with admin_engine.begin() as c:
        ainda_existe = (
            await c.execute(text("SELECT count(*) FROM transacoes WHERE id = :id"), {"id": tid})
        ).scalar()
    assert ainda_existe == 1


# ─── Transferência entre contas ────────────────
async def test_criar_transferencia_sucesso(client, usuario, admin_engine):
    origem = await _cria_conta(admin_engine, usuario["tenant_id"], "Corrente")
    destino = await _cria_conta(admin_engine, usuario["tenant_id"], "Poupança")
    resp = await client.post(
        "/api/v1/transacoes/transferencia",
        json={
            "conta_origem": "Corrente", "conta_destino": "Poupança",
            "valor": 200, "data": "2026-07-10", "descricao": "Reserva",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert len(body) == 2
    por_conta = {item["conta"]: item for item in body}
    assert por_conta["Corrente"]["tipo"] == "transferencia"
    assert por_conta["Corrente"]["valor"] == 200.0
    assert por_conta["Poupança"]["tipo"] == "transferencia"
    assert por_conta["Corrente"]["categoria"] is None

    async with admin_engine.begin() as c:
        linhas = (
            await c.execute(
                text(
                    "SELECT sentido, conta_id, transferencia_id FROM transacoes "
                    "WHERE descricao = 'Reserva'"
                )
            )
        ).fetchall()
    assert len(linhas) == 2
    sentidos = {l.sentido for l in linhas}
    assert sentidos == {"entrada", "saida"}
    transferencia_ids = {l.transferencia_id for l in linhas}
    assert len(transferencia_ids) == 1  # mesmo transferencia_id nas 2 pernas
    assert linhas[0].conta_id != linhas[1].conta_id


async def test_criar_transferencia_conta_origem_igual_destino_retorna_422(
    client, usuario, admin_engine
):
    await _cria_conta(admin_engine, usuario["tenant_id"], "Corrente")
    resp = await client.post(
        "/api/v1/transacoes/transferencia",
        json={
            "conta_origem": "Corrente", "conta_destino": "Corrente",
            "valor": 50, "data": "2026-07-10", "descricao": "Invalida",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_transferencia_conta_origem_inexistente_retorna_404(
    client, usuario, admin_engine
):
    await _cria_conta(admin_engine, usuario["tenant_id"], "Poupança")
    resp = await client.post(
        "/api/v1/transacoes/transferencia",
        json={
            "conta_origem": "Nao Existe", "conta_destino": "Poupança",
            "valor": 50, "data": "2026-07-10", "descricao": "X",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_criar_transferencia_conta_destino_inexistente_retorna_404(
    client, usuario, admin_engine
):
    await _cria_conta(admin_engine, usuario["tenant_id"], "Corrente")
    resp = await client.post(
        "/api/v1/transacoes/transferencia",
        json={
            "conta_origem": "Corrente", "conta_destino": "Nao Existe",
            "valor": 50, "data": "2026-07-10", "descricao": "X",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_criar_transferencia_valor_invalido_retorna_422(
    client, usuario, admin_engine
):
    await _cria_conta(admin_engine, usuario["tenant_id"], "Corrente")
    await _cria_conta(admin_engine, usuario["tenant_id"], "Poupança")
    resp = await client.post(
        "/api/v1/transacoes/transferencia",
        json={
            "conta_origem": "Corrente", "conta_destino": "Poupança",
            "valor": 0, "data": "2026-07-10", "descricao": "X",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_transferencia_sem_token_retorna_401(client):
    resp = await client.post(
        "/api/v1/transacoes/transferencia",
        json={
            "conta_origem": "A", "conta_destino": "B",
            "valor": 10, "data": "2026-07-10", "descricao": "X",
        },
    )
    assert resp.status_code == 401


# ─── Tags em transações ────────────────────────
async def test_criar_transacao_com_tags_novas(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa", "descricao": "Hotel", "valor": 300,
            "data": "2026-07-05", "conta": "Corrente",
            "tags": ["Viagem", "trabalho"],
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["tags"] == ["trabalho", "viagem"]


async def test_criar_transacao_reaproveita_tag_existente(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tags (tenant_id, nome) VALUES (:t, 'viagem')"),
            {"t": usuario["tenant_id"]},
        )
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa", "descricao": "Hotel", "valor": 300,
            "data": "2026-07-05", "conta": "Corrente", "tags": ["Viagem"],
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    async with admin_engine.connect() as c:
        total = (
            await c.execute(text("SELECT count(*) FROM tags WHERE nome = 'viagem'"))
        ).scalar()
    assert total == 1  # não duplicou a tag


async def test_criar_transacao_sem_tags(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    resp = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa", "descricao": "Mercado", "valor": 50,
            "data": "2026-07-05", "conta": "Corrente",
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["tags"] == []


async def test_atualizar_transacao_substitui_tags(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    criada = await client.post(
        "/api/v1/transacoes",
        json={
            "tipo": "despesa", "descricao": "Hotel", "valor": 300,
            "data": "2026-07-05", "conta": "Corrente", "tags": ["viagem"],
        },
        headers=usuario["headers"],
    )
    transacao_id = criada.json()["id"]
    resp = await client.put(
        f"/api/v1/transacoes/{transacao_id}",
        json={
            "tipo": "despesa", "descricao": "Hotel", "valor": 300,
            "data": "2026-07-05", "conta": "Corrente", "tags": ["trabalho"],
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["tags"] == ["trabalho"]


async def test_criar_transferencia_aplica_tags_nas_duas_pernas(
    client, usuario, admin_engine
):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO contas (tenant_id, nome, tipo, saldo_inicial) "
                "VALUES (:t, 'Poupança', 'poupanca', 0)"
            ),
            {"t": usuario["tenant_id"]},
        )
    resp = await client.post(
        "/api/v1/transacoes/transferencia",
        json={
            "conta_origem": "Corrente", "conta_destino": "Poupança",
            "valor": 100, "data": "2026-07-05", "descricao": "Reserva",
            "tags": ["reserva"],
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body[0]["tags"] == ["reserva"]
    assert body[1]["tags"] == ["reserva"]


async def test_transacoes_lista_retorna_tags(client, usuario, admin_engine):
    conta_id = await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    async with admin_engine.begin() as c:
        transacao_id = (
            await c.execute(
                text("SELECT id FROM transacoes WHERE conta_id = :c LIMIT 1"),
                {"c": conta_id},
            )
        ).scalar()
        tag_id = (
            await c.execute(
                text(
                    "INSERT INTO tags (tenant_id, nome) VALUES (:t, 'viagem') "
                    "RETURNING id"
                ),
                {"t": usuario["tenant_id"]},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO transacao_tags (transacao_id, tag_id, tenant_id) "
                "VALUES (:tr, :tg, :t)"
            ),
            {"tr": transacao_id, "tg": tag_id, "t": usuario["tenant_id"]},
        )
    resp = await client.get("/api/v1/transacoes", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    item = next(t for t in resp.json() if t["id"] == str(transacao_id))
    assert item["tags"] == ["viagem"]


async def test_transacoes_sem_tags_retorna_lista_vazia(client, usuario, admin_engine):
    await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    resp = await client.get("/api/v1/transacoes", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    assert all(t["tags"] == [] for t in resp.json())


async def test_deletar_transacao_remove_vinculos_de_tag(client, usuario, admin_engine):
    conta_id = await _conta_com_transacoes(admin_engine, usuario["tenant_id"])
    async with admin_engine.begin() as c:
        transacao_id = (
            await c.execute(
                text("SELECT id FROM transacoes WHERE conta_id = :c LIMIT 1"),
                {"c": conta_id},
            )
        ).scalar()
        tag_id = (
            await c.execute(
                text(
                    "INSERT INTO tags (tenant_id, nome) VALUES (:t, 'viagem') "
                    "RETURNING id"
                ),
                {"t": usuario["tenant_id"]},
            )
        ).scalar()
        await c.execute(
            text(
                "INSERT INTO transacao_tags (transacao_id, tag_id, tenant_id) "
                "VALUES (:tr, :tg, :t)"
            ),
            {"tr": transacao_id, "tg": tag_id, "t": usuario["tenant_id"]},
        )
    resp = await client.delete(
        f"/api/v1/transacoes/{transacao_id}", headers=usuario["headers"]
    )
    assert resp.status_code == 204
    async with admin_engine.connect() as c:
        vinculo = (
            await c.execute(
                text("SELECT count(*) FROM transacao_tags WHERE tag_id = :tg"),
                {"tg": tag_id},
            )
        ).scalar()
        tag_existe = (
            await c.execute(
                text("SELECT count(*) FROM tags WHERE id = :id"), {"id": tag_id}
            )
        ).scalar()
    assert vinculo == 0
    assert tag_existe == 1  # apagar a transação não apaga a tag
