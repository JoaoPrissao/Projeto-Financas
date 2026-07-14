"""Testes dos endpoints de agregação: dashboard, orçamentos, relatórios.

Cenário montado via `admin_engine` (bypassa RLS); asserções batem no que os
endpoints devolvem sob o role `financas_app` (RLS ativa). Datas de teste são
relativas a `date.today()` para não depender de quando a suíte roda.
"""

import uuid
from datetime import date

from sqlalchemy import text


async def _cria_conta(admin_engine, tenant_id, nome="Corrente"):
    async with admin_engine.begin() as c:
        conta_id = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo, saldo_inicial) "
                    "VALUES (:t, :n, 'corrente', 0) RETURNING id"
                ),
                {"t": tenant_id, "n": nome},
            )
        ).scalar()
    return conta_id


async def _categoria_despesa(admin_engine, nome="Alimentação"):
    async with admin_engine.begin() as c:
        cat_id = (
            await c.execute(
                text("SELECT id FROM categorias WHERE nome = :n AND tipo = 'despesa'"),
                {"n": nome},
            )
        ).scalar()
    return cat_id


async def _insere_transacao(
    admin_engine, tenant_id, conta_id, tipo, valor, data_, descricao,
    categoria_id=None,
):
    sentido = "saida" if tipo == "despesa" else "entrada"
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO transacoes "
                "(tenant_id, conta_id, categoria_id, tipo, sentido, valor, data, descricao) "
                "VALUES (:t, :c, :cat, :tipo, :sentido, :valor, :data, :desc)"
            ),
            {
                "t": tenant_id, "c": conta_id, "cat": categoria_id,
                "tipo": tipo, "sentido": sentido, "valor": valor,
                "data": data_, "desc": descricao,
            },
        )


def _dia_seguro(mes_offset=0, dia=5):
    """Data no mês corrente +/- offset, sempre em dia válido (<=28)."""
    hoje = date.today()
    ano, mes = hoje.year, hoje.month + mes_offset
    while mes < 1:
        mes += 12
        ano -= 1
    while mes > 12:
        mes -= 12
        ano += 1
    return date(ano, mes, dia)


# ─── GET /dashboard ────────────────────────────
async def test_dashboard_resumo_mes_corrente(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "receita", 1000,
        _dia_seguro(0), "Salario",
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 300,
        _dia_seguro(0), "Mercado",
    )
    # fora do mes corrente -> nao entra
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 999,
        _dia_seguro(-1), "Mes Passado",
    )
    # transferencia -> nunca entra nas agregacoes
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO transacoes "
                "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                "VALUES (:t, :c, 'transferencia', 'saida', 500, :data, 'Transf')"
            ),
            {"t": usuario["tenant_id"], "c": conta, "data": _dia_seguro(0)},
        )

    resp = await client.get("/api/v1/dashboard", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["receitas"] == 1000.0
    assert body["despesas"] == 300.0
    assert body["resultado"] == 700.0
    assert body["quantidade"] == 2


async def test_dashboard_sem_transacoes_retorna_zeros(client, usuario):
    resp = await client.get("/api/v1/dashboard", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body == {
        "receitas": 0.0, "despesas": 0.0, "resultado": 0.0, "quantidade": 0,
    }


async def test_dashboard_isola_por_tenant(client, usuario, admin_engine):
    outro = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'Outro')"),
            {"t": outro},
        )
    conta_alheia = await _cria_conta(admin_engine, outro, "Conta Alheia")
    await _insere_transacao(
        admin_engine, outro, conta_alheia, "receita", 5000,
        _dia_seguro(0), "Renda Alheia",
    )
    resp = await client.get("/api/v1/dashboard", headers=usuario["headers"])
    assert resp.json()["receitas"] == 0.0


# ─── GET /orcamentos ───────────────────────────
async def test_orcamentos_calcula_status_e_disponivel(
    client, usuario, admin_engine
):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_id = await _categoria_despesa(admin_engine, "Alimentação")
    hoje = date.today()
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO orcamentos (tenant_id, categoria_id, ano, mes, valor_limite) "
                "VALUES (:t, :cat, :ano, :mes, 200)"
            ),
            {"t": usuario["tenant_id"], "cat": cat_id, "ano": hoje.year, "mes": hoje.month},
        )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 100,
        _dia_seguro(0), "Mercado", categoria_id=cat_id,
    )

    resp = await client.get("/api/v1/orcamentos", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 1
    orc = body[0]
    assert orc["nome"] == "Alimentação"
    assert orc["categoria"] == "Alimentação"
    assert orc["limite"] == 200.0
    assert orc["usado"] == 100.0
    assert orc["disponivel"] == 100.0
    assert orc["percentual"] == 50.0
    assert orc["status"] == "ok"


async def test_orcamentos_status_alerta_e_estourado(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_alerta = await _categoria_despesa(admin_engine, "Transporte")
    cat_estourado = await _categoria_despesa(admin_engine, "Lazer")
    hoje = date.today()
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO orcamentos (tenant_id, categoria_id, ano, mes, valor_limite) "
                "VALUES (:t, :cat, :ano, :mes, 100)"
            ),
            {"t": usuario["tenant_id"], "cat": cat_alerta, "ano": hoje.year, "mes": hoje.month},
        )
        await c.execute(
            text(
                "INSERT INTO orcamentos (tenant_id, categoria_id, ano, mes, valor_limite) "
                "VALUES (:t, :cat, :ano, :mes, 100)"
            ),
            {"t": usuario["tenant_id"], "cat": cat_estourado, "ano": hoje.year, "mes": hoje.month},
        )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 85,
        _dia_seguro(0), "Onibus", categoria_id=cat_alerta,
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 150,
        _dia_seguro(0), "Cinema", categoria_id=cat_estourado,
    )

    resp = await client.get("/api/v1/orcamentos", headers=usuario["headers"])
    body = {o["categoria"]: o for o in resp.json()}
    assert body["Transporte"]["status"] == "alerta"
    assert body["Lazer"]["status"] == "estourado"
    assert body["Lazer"]["disponivel"] == -50.0


async def test_orcamentos_isola_por_tenant(client, usuario, admin_engine):
    outro = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'Outro')"),
            {"t": outro},
        )
    cat_id = await _categoria_despesa(admin_engine, "Saúde")
    hoje = date.today()
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO orcamentos (tenant_id, categoria_id, ano, mes, valor_limite) "
                "VALUES (:t, :cat, :ano, :mes, 500)"
            ),
            {"t": outro, "cat": cat_id, "ano": hoje.year, "mes": hoje.month},
        )
    resp = await client.get("/api/v1/orcamentos", headers=usuario["headers"])
    assert resp.json() == []


# ─── POST /orcamentos ──────────────────────────
async def test_criar_orcamento_sucesso(client, usuario):
    hoje = date.today()
    resp = await client.post(
        "/api/v1/orcamentos",
        json={
            "categoria": "Alimentação", "ano": hoje.year, "mes": hoje.month,
            "limite": 200,
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["categoria"] == "Alimentação"
    assert body["nome"] == "Alimentação"
    assert body["limite"] == 200.0
    assert body["usado"] == 0.0
    assert body["disponivel"] == 200.0
    assert body["status"] == "ok"


async def test_criar_orcamento_calcula_usado_existente(
    client, usuario, admin_engine
):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_id = await _categoria_despesa(admin_engine, "Transporte")
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 60,
        _dia_seguro(0), "Onibus", categoria_id=cat_id,
    )
    hoje = date.today()
    resp = await client.post(
        "/api/v1/orcamentos",
        json={
            "categoria": "Transporte", "ano": hoje.year, "mes": hoje.month,
            "limite": 100,
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["usado"] == 60.0
    assert body["disponivel"] == 40.0
    assert body["status"] == "ok"


async def test_criar_orcamento_categoria_inexistente_retorna_404(client, usuario):
    hoje = date.today()
    resp = await client.post(
        "/api/v1/orcamentos",
        json={
            "categoria": "Categoria Fantasma", "ano": hoje.year,
            "mes": hoje.month, "limite": 100,
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_criar_orcamento_duplicado_retorna_409(client, usuario):
    hoje = date.today()
    payload = {
        "categoria": "Lazer", "ano": hoje.year, "mes": hoje.month, "limite": 100,
    }
    primeira = await client.post(
        "/api/v1/orcamentos", json=payload, headers=usuario["headers"]
    )
    assert primeira.status_code == 201, primeira.text
    segunda = await client.post(
        "/api/v1/orcamentos", json=payload, headers=usuario["headers"]
    )
    assert segunda.status_code == 409


async def test_criar_orcamento_limite_invalido_retorna_422(client, usuario):
    hoje = date.today()
    resp = await client.post(
        "/api/v1/orcamentos",
        json={
            "categoria": "Educação", "ano": hoje.year, "mes": hoje.month,
            "limite": 0,
        },
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_orcamento_mes_invalido_retorna_422(client, usuario):
    resp = await client.post(
        "/api/v1/orcamentos",
        json={"categoria": "Educação", "ano": 2026, "mes": 13, "limite": 100},
        headers=usuario["headers"],
    )
    assert resp.status_code == 422


async def test_criar_orcamento_sem_token_retorna_401(client):
    resp = await client.post(
        "/api/v1/orcamentos",
        json={"categoria": "Educação", "ano": 2026, "mes": 7, "limite": 100},
    )
    assert resp.status_code == 401


# ─── GET /relatorios ───────────────────────────
async def test_relatorios_agrupa_por_categoria_e_tipo(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_mercado = await _categoria_despesa(admin_engine, "Alimentação")
    async with admin_engine.begin() as c:
        cat_salario = (
            await c.execute(
                text("SELECT id FROM categorias WHERE nome = 'Salário' AND tipo = 'receita'")
            )
        ).scalar()

    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 50,
        _dia_seguro(0), "Mercado 1", categoria_id=cat_mercado,
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 30,
        _dia_seguro(0), "Mercado 2", categoria_id=cat_mercado,
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "receita", 2000,
        _dia_seguro(0), "Salario", categoria_id=cat_salario,
    )
    # fora do periodo -> nao entra
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 999,
        _dia_seguro(-1), "Mes Passado", categoria_id=cat_mercado,
    )
    # transferencia -> nunca entra
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO transacoes "
                "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                "VALUES (:t, :c, 'transferencia', 'saida', 500, :data, 'Transf')"
            ),
            {"t": usuario["tenant_id"], "c": conta, "data": _dia_seguro(0)},
        )

    resp = await client.get("/api/v1/relatorios", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = {(r["categoria"], r["tipo"]): r for r in resp.json()}

    alimentacao = body[("Alimentação", "despesa")]
    assert alimentacao["total"] == 80.0
    assert alimentacao["quantidade"] == 2

    salario = body[("Salário", "receita")]
    assert salario["total"] == 2000.0
    assert salario["quantidade"] == 1

    assert ("Transf", "transferencia") not in body


async def test_relatorios_sem_categoria_agrupa_como_none(
    client, usuario, admin_engine
):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 20,
        _dia_seguro(0), "Sem Categoria",
    )
    resp = await client.get("/api/v1/relatorios", headers=usuario["headers"])
    body = resp.json()
    assert len(body) == 1
    assert body[0]["categoria"] is None
    assert body[0]["total"] == 20.0


async def test_relatorios_filtra_por_ano_mes_explicito(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_id = await _categoria_despesa(admin_engine, "Lazer")
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 40,
        _dia_seguro(-1), "Mes Passado", categoria_id=cat_id,
    )
    passado = _dia_seguro(-1)
    resp = await client.get(
        f"/api/v1/relatorios?ano={passado.year}&mes={passado.month}",
        headers=usuario["headers"],
    )
    body = resp.json()
    assert len(body) == 1
    assert body[0]["categoria"] == "Lazer"
    assert body[0]["total"] == 40.0

    # mes corrente nao tem essa transacao
    resp_atual = await client.get("/api/v1/relatorios", headers=usuario["headers"])
    assert resp_atual.json() == []


async def test_relatorios_isola_por_tenant(client, usuario, admin_engine):
    outro = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'Outro')"),
            {"t": outro},
        )
    conta_alheia = await _cria_conta(admin_engine, outro, "Conta Alheia")
    await _insere_transacao(
        admin_engine, outro, conta_alheia, "despesa", 999,
        _dia_seguro(0), "Alheia",
    )
    resp = await client.get("/api/v1/relatorios", headers=usuario["headers"])
    assert resp.json() == []


async def test_relatorios_inclui_cor_da_categoria(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_id = await _categoria_despesa(admin_engine, "Alimentação")
    async with admin_engine.begin() as c:
        cor = (
            await c.execute(
                text("SELECT cor FROM categorias WHERE id = :id"), {"id": cat_id}
            )
        ).scalar()
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 50,
        _dia_seguro(0), "Mercado", categoria_id=cat_id,
    )
    resp = await client.get("/api/v1/relatorios", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    linha = resp.json()[0]
    assert linha["categoria"] == "Alimentação"
    assert linha["cor"] == cor  # pode ser None se a categoria não tiver cor; casa com o banco


async def test_relatorios_granularidade_trimestre(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_id = await _categoria_despesa(admin_engine, "Lazer")
    # Q2/2020: abril e maio entram; agosto (Q3) não
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 40,
        date(2020, 4, 10), "Abril", categoria_id=cat_id,
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 60,
        date(2020, 5, 10), "Maio", categoria_id=cat_id,
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 999,
        date(2020, 8, 10), "Agosto", categoria_id=cat_id,
    )
    resp = await client.get(
        "/api/v1/relatorios?granularidade=trimestre&ano=2020&mes=5",
        headers=usuario["headers"],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 1
    assert body[0]["categoria"] == "Lazer"
    assert body[0]["total"] == 100.0  # 40 + 60, sem o agosto
    assert body[0]["quantidade"] == 2


async def test_relatorios_granularidade_ano(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_id = await _categoria_despesa(admin_engine, "Transporte")
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 30,
        date(2020, 2, 10), "Fev", categoria_id=cat_id,
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 70,
        date(2020, 11, 10), "Nov", categoria_id=cat_id,
    )
    # ano diferente -> não entra
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 999,
        date(2019, 6, 10), "2019", categoria_id=cat_id,
    )
    resp = await client.get(
        "/api/v1/relatorios?granularidade=ano&ano=2020",
        headers=usuario["headers"],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 1
    assert body[0]["total"] == 100.0  # 30 + 70
    assert body[0]["quantidade"] == 2


async def test_relatorios_granularidade_invalida_retorna_422(client, usuario):
    resp = await client.get(
        "/api/v1/relatorios?granularidade=semana", headers=usuario["headers"]
    )
    assert resp.status_code == 422


# ─── GET /relatorios/evolucao ──────────────────
async def test_evolucao_retorna_12_meses_ordenados(client, usuario):
    resp = await client.get("/api/v1/relatorios/evolucao", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body) == 12
    # ordenado do mais antigo ao mais recente; último é o mês corrente
    hoje = date.today()
    assert body[-1]["ano"] == hoje.year
    assert body[-1]["mes"] == hoje.month
    # sem transações -> tudo zero
    assert all(item["receitas"] == 0.0 and item["despesas"] == 0.0 for item in body)


async def test_evolucao_agrega_por_mes_e_tipo(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    # mês corrente: receita 1000 + despesa 300
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "receita", 1000,
        _dia_seguro(0), "Salario",
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 300,
        _dia_seguro(0), "Mercado",
    )
    # mês passado (dentro da janela): despesa 200
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 200,
        _dia_seguro(-1), "Mes passado",
    )
    # 12 meses atrás (fora da janela de 12): não deve aparecer
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 999,
        _dia_seguro(-12), "Fora da janela",
    )
    # transferência no mês corrente: nunca entra
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO transacoes "
                "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                "VALUES (:t, :c, 'transferencia', 'saida', 500, :data, 'Transf')"
            ),
            {"t": usuario["tenant_id"], "c": conta, "data": _dia_seguro(0)},
        )

    resp = await client.get("/api/v1/relatorios/evolucao", headers=usuario["headers"])
    body = resp.json()
    assert len(body) == 12
    corrente = body[-1]
    assert corrente["receitas"] == 1000.0
    assert corrente["despesas"] == 300.0  # transferência excluída
    passado = body[-2]
    assert passado["despesas"] == 200.0
    assert passado["receitas"] == 0.0
    # a transação de 12 meses atrás caiu fora da janela: soma total de despesas nos 12 meses
    total_despesas = sum(item["despesas"] for item in body)
    assert total_despesas == 500.0  # 300 + 200, sem o 999


async def test_evolucao_isola_por_tenant(client, usuario, admin_engine):
    outro = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'Outro')"),
            {"t": outro},
        )
    conta_alheia = await _cria_conta(admin_engine, outro, "Conta Alheia")
    await _insere_transacao(
        admin_engine, outro, conta_alheia, "receita", 5000,
        _dia_seguro(0), "Alheia",
    )
    resp = await client.get("/api/v1/relatorios/evolucao", headers=usuario["headers"])
    body = resp.json()
    assert all(item["receitas"] == 0.0 for item in body)


# ─── GET /relatorios/insights ──────────────────
async def test_insights_resultado_positivo_e_categoria(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat_mor = await _categoria_despesa(admin_engine, "Moradia")
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "receita", 1000,
        _dia_seguro(0), "Salario",
    )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 300,
        _dia_seguro(0), "Aluguel", categoria_id=cat_mor,
    )
    resp = await client.get("/api/v1/relatorios/insights", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    titulos = [i["titulo"] for i in body]
    assert "Resultado positivo" in titulos
    resultado = next(i for i in body if i["titulo"] == "Resultado positivo")
    assert "700" in resultado["descricao"]
    assert resultado["tom"] == "positivo"
    # categoria dominante (Moradia = 100% das despesas)
    assert any("Moradia" in i["titulo"] and i["tom"] == "ambar" for i in body)


async def test_insights_resultado_negativo(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 500,
        _dia_seguro(0), "Gasto",
    )
    resp = await client.get("/api/v1/relatorios/insights", headers=usuario["headers"])
    body = resp.json()
    neg = next(i for i in body if i["titulo"] == "Resultado negativo")
    assert neg["tom"] == "negativo"
    assert "500" in neg["descricao"] and "déficit" in neg["descricao"]


async def test_insights_comparacao_mes_anterior_alta(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    # mes anterior: 200 em despesas
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 200,
        _dia_seguro(-1), "Mes passado",
    )
    # mes atual: 300 -> 50% acima
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 300,
        _dia_seguro(0), "Mes atual",
    )
    resp = await client.get("/api/v1/relatorios/insights", headers=usuario["headers"])
    body = resp.json()
    alta = next(i for i in body if i["titulo"] == "Despesas em alta")
    assert "50%" in alta["descricao"]
    assert alta["tom"] == "ambar"


async def test_insights_orcamento_estourado(client, usuario, admin_engine):
    conta = await _cria_conta(admin_engine, usuario["tenant_id"])
    cat = await _categoria_despesa(admin_engine, "Lazer")
    hoje = date.today()
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO orcamentos (tenant_id, categoria_id, ano, mes, valor_limite) "
                "VALUES (:t, :cat, :ano, :mes, 100)"
            ),
            {"t": usuario["tenant_id"], "cat": cat, "ano": hoje.year, "mes": hoje.month},
        )
    await _insere_transacao(
        admin_engine, usuario["tenant_id"], conta, "despesa", 150,
        _dia_seguro(0), "Estouro", categoria_id=cat,
    )
    resp = await client.get("/api/v1/relatorios/insights", headers=usuario["headers"])
    body = resp.json()
    orc = next(i for i in body if i["titulo"] == "Orçamento estourado")
    assert "Lazer" in orc["descricao"]
    assert "150%" in orc["descricao"]
    assert orc["tom"] == "negativo"


async def test_insights_mes_vazio_retorna_lista_vazia(client, usuario):
    resp = await client.get("/api/v1/relatorios/insights", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    assert resp.json() == []


async def test_insights_isola_por_tenant(client, usuario, admin_engine):
    import uuid as _uuid
    outro = _uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'Outro')"), {"t": outro}
        )
    conta_alheia = await _cria_conta(admin_engine, outro, "Alheia")
    await _insere_transacao(
        admin_engine, outro, conta_alheia, "despesa", 999, _dia_seguro(0), "Alheia",
    )
    resp = await client.get("/api/v1/relatorios/insights", headers=usuario["headers"])
    assert resp.json() == []
