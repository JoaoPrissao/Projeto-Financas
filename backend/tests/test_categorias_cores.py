"""Cores das categorias globais do seed (UI-01/FU-cores)."""

import re

from sqlalchemy import text

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


async def _globais(admin_engine):
    async with admin_engine.connect() as c:
        return (
            await c.execute(
                text("SELECT nome, tipo, cor FROM categorias WHERE tenant_id IS NULL")
            )
        ).all()


async def test_globais_tem_cor_hex(admin_engine):
    globais = await _globais(admin_engine)
    assert len(globais) == 13
    for nome, tipo, cor in globais:
        assert cor is not None and HEX.match(cor), (nome, tipo, cor)


async def test_cores_de_despesa_sao_distintas(admin_engine):
    cores = [cor for _nome, tipo, cor in await _globais(admin_engine) if tipo == "despesa"]
    assert len(cores) == 9
    assert len(set(cores)) == 9


async def test_api_devolve_cor_das_globais(client):
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": "cores@ex.com", "senha": "senha-forte-123", "nome": "Cores"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    resp = await client.get(
        "/api/v1/categorias", headers={"Authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200, resp.text
    globais = [cat for cat in resp.json() if cat["global"]]
    assert len(globais) == 13
    assert all(cat["cor"] for cat in globais)


def test_upgrade_nao_sobrescreve_cor_existente(banco_migracao):
    admin, _app, migrar = banco_migracao
    migrar("c3d5f7a9b1e2")
    with admin.begin() as db:
        db.execute(text(
            "UPDATE categorias SET cor = '#123456' "
            "WHERE tenant_id IS NULL AND nome = 'Moradia'"
        ))

    migrar("head")

    with admin.connect() as db:
        cores = dict(db.execute(text(
            "SELECT nome, cor FROM categorias WHERE tenant_id IS NULL AND tipo = 'despesa'"
        )).all())
    assert cores["Moradia"] == "#123456"
    assert cores["Alimentação"] == "#E4A93F"
    assert all(cor is not None for cor in cores.values())
