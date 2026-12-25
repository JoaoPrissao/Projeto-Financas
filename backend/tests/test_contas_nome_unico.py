"""Unicidade do nome de conta por tenant na API (CORE-01/B2)."""

import uuid

from sqlalchemy import text

URL = "/api/v1/contas"


async def _post(client, usuario, nome, **extra):
    corpo = {"nome": nome, "tipo": "corrente", **extra}
    return await client.post(URL, json=corpo, headers=usuario["headers"])


async def _nomes(client, usuario):
    resp = await client.get(URL, headers=usuario["headers"])
    return [c["nome"] for c in resp.json()]


async def test_criar_conta_homonima_retorna_409(client, usuario):
    assert (await _post(client, usuario, "Nubank")).status_code == 201

    resp = await _post(client, usuario, "Nubank")

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Já existe uma conta com esse nome."
    assert (await _nomes(client, usuario)).count("Nubank") == 1


async def test_criar_conta_homonima_ignora_caixa_e_espacos(client, usuario):
    assert (await _post(client, usuario, "Nubank")).status_code == 201

    resp = await _post(client, usuario, "  nubank  ")

    assert resp.status_code == 409, resp.text


async def test_criar_conta_grava_nome_sem_espacos_nas_pontas(client, usuario):
    resp = await _post(client, usuario, "  Carteira  ")

    assert resp.status_code == 201, resp.text
    assert resp.json()["nome"] == "Carteira"
    assert "Carteira" in await _nomes(client, usuario)


async def test_criar_conta_nome_so_espacos_retorna_422(client, usuario):
    resp = await _post(client, usuario, "   ")

    assert resp.status_code == 422, resp.text


async def test_criar_conta_mesmo_nome_em_outro_tenant_passa(
    client, usuario, admin_engine
):
    outro = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'Outro')"), {"t": outro}
        )
        await c.execute(
            text(
                "INSERT INTO contas (tenant_id, nome, tipo) "
                "VALUES (:t, 'Nubank', 'corrente')"
            ),
            {"t": outro},
        )

    resp = await _post(client, usuario, "Nubank")

    assert resp.status_code == 201, resp.text


async def test_criar_conta_homonima_cartao_tambem_retorna_409(client, usuario):
    assert (await _post(client, usuario, "Nubank")).status_code == 201

    resp = await _post(
        client,
        usuario,
        "Nubank",
        tipo="cartao_credito",
        limite=5000,
        dia_fechamento=10,
        dia_vencimento=17,
    )

    assert resp.status_code == 409, resp.text
