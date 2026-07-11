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


async def test_renomear_tag_sucesso(client, usuario):
    criada = await client.post(
        "/api/v1/tags", json={"nome": "viagem"}, headers=usuario["headers"]
    )
    tag_id = criada.json()["id"]
    resp = await client.put(
        f"/api/v1/tags/{tag_id}",
        json={"nome": "Viagem 2026"},
        headers=usuario["headers"],
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["nome"] == "viagem 2026"


async def test_renomear_tag_para_nome_existente_retorna_409(client, usuario):
    await client.post(
        "/api/v1/tags", json={"nome": "viagem"}, headers=usuario["headers"]
    )
    criada = await client.post(
        "/api/v1/tags", json={"nome": "trabalho"}, headers=usuario["headers"]
    )
    tag_id = criada.json()["id"]
    resp = await client.put(
        f"/api/v1/tags/{tag_id}",
        json={"nome": "Viagem"},
        headers=usuario["headers"],
    )
    assert resp.status_code == 409


async def test_renomear_tag_inexistente_retorna_404(client, usuario):
    resp = await client.put(
        f"/api/v1/tags/{uuid.uuid4()}",
        json={"nome": "viagem"},
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_renomear_tag_de_outro_tenant_retorna_404(client, usuario, admin_engine):
    tid_b = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'B')"), {"t": tid_b}
        )
        tag_id = (
            await c.execute(
                text(
                    "INSERT INTO tags (tenant_id, nome) VALUES (:t, 'alheia') "
                    "RETURNING id"
                ),
                {"t": tid_b},
            )
        ).scalar()
    resp = await client.put(
        f"/api/v1/tags/{tag_id}",
        json={"nome": "roubada"},
        headers=usuario["headers"],
    )
    assert resp.status_code == 404


async def test_deletar_tag_sucesso(client, usuario):
    criada = await client.post(
        "/api/v1/tags", json={"nome": "viagem"}, headers=usuario["headers"]
    )
    tag_id = criada.json()["id"]
    resp = await client.delete(f"/api/v1/tags/{tag_id}", headers=usuario["headers"])
    assert resp.status_code == 204
    resp = await client.get("/api/v1/tags", headers=usuario["headers"])
    assert resp.json() == []


async def test_deletar_tag_inexistente_retorna_404(client, usuario):
    resp = await client.delete(
        f"/api/v1/tags/{uuid.uuid4()}", headers=usuario["headers"]
    )
    assert resp.status_code == 404


async def test_deletar_tag_desvincula_sem_apagar_transacao(
    client, usuario, admin_engine
):
    async with admin_engine.begin() as c:
        conta_id = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'Corrente', 'corrente') RETURNING id"
                ),
                {"t": usuario["tenant_id"]},
            )
        ).scalar()
        transacao_id = (
            await c.execute(
                text(
                    "INSERT INTO transacoes "
                    "(tenant_id, conta_id, tipo, sentido, valor, data, descricao) "
                    "VALUES (:t, :c, 'despesa', 'saida', 10, '2026-07-01', 'X') "
                    "RETURNING id"
                ),
                {"t": usuario["tenant_id"], "c": conta_id},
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

    resp = await client.delete(f"/api/v1/tags/{tag_id}", headers=usuario["headers"])
    assert resp.status_code == 204

    async with admin_engine.connect() as c:
        vinculo = (
            await c.execute(
                text("SELECT count(*) FROM transacao_tags WHERE tag_id = :tg"),
                {"tg": tag_id},
            )
        ).scalar()
        transacao_existe = (
            await c.execute(
                text("SELECT count(*) FROM transacoes WHERE id = :id"),
                {"id": transacao_id},
            )
        ).scalar()
    assert vinculo == 0
    assert transacao_existe == 1
