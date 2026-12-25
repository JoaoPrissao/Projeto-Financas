"""Filtros de data e paginação de GET /transacoes (QUAL-01, lacunas do 06-05).

Só o filtro `tipo` era testado. Aqui entram `data_inicio`/`data_fim` (limites
inclusivos), a ordem `data DESC`, `limit`/`offset` e os 422 de parâmetro
inválido. O cenário é montado via `admin_engine` com uma data distinta por
transação, para que a ordem de criação (desempate) não decida nenhum assert.
"""

from datetime import date

import pytest
from sqlalchemy import text

# (tipo, sentido, descricao, data) — datas todas distintas.
_CENARIO = [
    ("despesa", "saida", "D1", "2026-03-01"),
    ("receita", "entrada", "R1", "2026-03-10"),
    ("despesa", "saida", "D2", "2026-03-20"),
    ("despesa", "saida", "D3", "2026-04-05"),
]


async def _monta_cenario(admin_engine, tenant_id):
    async with admin_engine.begin() as c:
        conta_id = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo, saldo_inicial) "
                    "VALUES (:t, 'Corrente', 'corrente', 0) RETURNING id"
                ),
                {"t": tenant_id},
            )
        ).scalar()
        for tipo, sentido, descricao, data in _CENARIO:
            await c.execute(
                text(
                    "INSERT INTO transacoes "
                    "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                    "VALUES (:t, :c, :tipo, :s, 10, :d, :desc)"
                ),
                {
                    "t": tenant_id,
                    "c": conta_id,
                    "tipo": tipo,
                    "s": sentido,
                    "d": date.fromisoformat(data),
                    "desc": descricao,
                },
            )


async def _datas(client, usuario, query=""):
    resp = await client.get(
        f"/api/v1/transacoes{query}", headers=usuario["headers"]
    )
    assert resp.status_code == 200, resp.text
    return [t["data"] for t in resp.json()]


async def test_filtra_por_data_inicio_inclusiva(client, usuario, admin_engine):
    await _monta_cenario(admin_engine, usuario["tenant_id"])
    datas = await _datas(client, usuario, "?data_inicio=2026-03-10")
    assert datas == ["2026-04-05", "2026-03-20", "2026-03-10"]


async def test_filtra_por_data_fim_inclusiva(client, usuario, admin_engine):
    await _monta_cenario(admin_engine, usuario["tenant_id"])
    datas = await _datas(client, usuario, "?data_fim=2026-03-10")
    assert datas == ["2026-03-10", "2026-03-01"]


async def test_filtra_por_intervalo_e_tipo(client, usuario, admin_engine):
    await _monta_cenario(admin_engine, usuario["tenant_id"])
    datas = await _datas(
        client,
        usuario,
        "?data_inicio=2026-03-01&data_fim=2026-03-31&tipo=despesa",
    )
    assert datas == ["2026-03-20", "2026-03-01"]


async def test_ordena_por_data_desc(client, usuario, admin_engine):
    await _monta_cenario(admin_engine, usuario["tenant_id"])
    datas = await _datas(client, usuario)
    assert datas == ["2026-04-05", "2026-03-20", "2026-03-10", "2026-03-01"]


async def test_pagina_com_limit_e_offset(client, usuario, admin_engine):
    await _monta_cenario(admin_engine, usuario["tenant_id"])
    assert await _datas(client, usuario, "?limit=2&offset=1") == [
        "2026-03-20",
        "2026-03-10",
    ]
    assert await _datas(client, usuario, "?offset=4") == []


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=201",
        "offset=-1",
        "data_inicio=2026-13-01",
        "data_fim=ontem",
    ],
)
async def test_parametros_invalidos_retornam_422(client, usuario, query):
    resp = await client.get(
        f"/api/v1/transacoes?{query}", headers=usuario["headers"]
    )
    assert resp.status_code == 422, resp.text


async def test_limit_200_aceito(client, usuario):
    resp = await client.get(
        "/api/v1/transacoes?limit=200", headers=usuario["headers"]
    )
    assert resp.status_code == 200, resp.text
