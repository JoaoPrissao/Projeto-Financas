"""Testes do CRUD de tags (/api/v1/tags)."""

import uuid

from sqlalchemy import text


async def test_tags_lista_vazia(client, usuario):
    resp = await client.get("/api/v1/tags", headers=usuario["headers"])
    assert resp.status_code == 200, resp.text
    assert resp.json() == []


async def test_tags_sem_token_retorna_401(client):
    resp = await client.get("/api/v1/tags")
    assert resp.status_code == 401


async def test_criar_tag_sucesso(client, usuario):
    resp = await client.post(
        "/api/v1/tags", json={"nome": "Viagem"}, headers=usuario["headers"]
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["nome"] == "viagem"  # normalizado lowercase


async def test_criar_tag_aparece_no_get(client, usuario):
    await client.post(
        "/api/v1/tags", json={"nome": "trabalho"}, headers=usuario["headers"]
    )
    resp = await client.get("/api/v1/tags", headers=usuario["headers"])
    nomes = {t["nome"] for t in resp.json()}
    assert nomes == {"trabalho"}


async def test_criar_tag_duplicada_case_insensitive_retorna_409(client, usuario):
    await client.post(
        "/api/v1/tags", json={"nome": "viagem"}, headers=usuario["headers"]
    )
    resp = await client.post(
        "/api/v1/tags", json={"nome": "Viagem"}, headers=usuario["headers"]
    )
    assert resp.status_code == 409


async def test_criar_tag_nome_vazio_retorna_422(client, usuario):
    resp = await client.post(
        "/api/v1/tags", json={"nome": "   "}, headers=usuario["headers"]
    )
    assert resp.status_code == 422


async def test_criar_tag_nome_muito_longo_retorna_422(client, usuario):
    resp = await client.post(
        "/api/v1/tags", json={"nome": "a" * 41}, headers=usuario["headers"]
    )
    assert resp.status_code == 422


async def test_criar_tag_sem_token_retorna_401(client):
    resp = await client.post("/api/v1/tags", json={"nome": "viagem"})
    assert resp.status_code == 401


async def test_tags_isola_por_tenant(client, usuario, admin_engine):
    tid_b = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'B')"), {"t": tid_b}
        )
        await c.execute(
            text("INSERT INTO tags (tenant_id, nome) VALUES (:t, 'alheia')"),
            {"t": tid_b},
        )
    resp = await client.get("/api/v1/tags", headers=usuario["headers"])
    nomes = {t["nome"] for t in resp.json()}
    assert "alheia" not in nomes
