"""Testes do logout com revogação do refresh token (AUTH-01/D1).

O logout grava o `jti` do refresh na lista de revogados; `/auth/refresh` recusa
refresh revogado ou sem `jti`. Cada refresh tem jti próprio: sair de uma sessão
não afeta as outras.
"""

import uuid
from datetime import timedelta

from sqlalchemy import text

from app.core.security import criar_refresh_token, criar_token, verificar_token


async def _signup(client, email="user@ex.com", senha="senha-forte-123", nome="User"):
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "senha": senha, "nome": nome},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _login(client, email="user@ex.com", senha="senha-forte-123"):
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "senha": senha}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _logout(client, refresh_token):
    return await client.post(
        "/api/v1/auth/logout", json={"refresh_token": refresh_token}
    )


async def _refresh(client, refresh_token):
    return await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )


async def _total_revogados(admin_engine):
    async with admin_engine.connect() as c:
        return await c.scalar(text("SELECT count(*) FROM refresh_tokens_revogados"))


async def test_refresh_emitido_tem_jti(client):
    tokens = await _signup(client)
    refresh = verificar_token(tokens["refresh_token"])
    assert str(uuid.UUID(refresh["jti"])) == refresh["jti"]
    assert "jti" not in verificar_token(tokens["access_token"])
    outro = await _login(client)
    assert verificar_token(outro["refresh_token"])["jti"] != refresh["jti"]


async def test_logout_revoga_refresh(client):
    tokens = await _signup(client)
    resp = await _logout(client, tokens["refresh_token"])
    assert resp.status_code == 204
    assert resp.content == b""
    resp = await _refresh(client, tokens["refresh_token"])
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Token de refresh inválido."


async def test_logout_nao_afeta_outra_sessao(client):
    primeira = await _signup(client)
    segunda = await _login(client)
    assert (await _logout(client, primeira["refresh_token"])).status_code == 204
    assert (await _refresh(client, segunda["refresh_token"])).status_code == 200


async def test_refresh_renovado_continua_valendo_ate_logout(client):
    inicial = await _signup(client)
    resp = await _refresh(client, inicial["refresh_token"])
    assert resp.status_code == 200
    novo = resp.json()
    # Sem rotação: o refresh antigo ainda renova.
    assert (await _refresh(client, inicial["refresh_token"])).status_code == 200
    assert (await _logout(client, novo["refresh_token"])).status_code == 204
    assert (await _refresh(client, novo["refresh_token"])).status_code == 401
    # Cada jti é independente.
    assert (await _refresh(client, inicial["refresh_token"])).status_code == 200


async def test_logout_idempotente(client):
    tokens = await _signup(client)
    assert (await _logout(client, tokens["refresh_token"])).status_code == 204
    assert (await _logout(client, tokens["refresh_token"])).status_code == 204


async def test_logout_token_invalido_retorna_204(client, admin_engine):
    tokens = await _signup(client)
    expirado = criar_token(
        {"sub": str(uuid.uuid4()), "tenant_id": str(uuid.uuid4()),
         "type": "refresh", "jti": str(uuid.uuid4())},
        timedelta(seconds=-1),
    )
    antes = await _total_revogados(admin_engine)
    for token in ("lixo", tokens["access_token"], expirado):
        assert (await _logout(client, token)).status_code == 204
    assert await _total_revogados(admin_engine) == antes


async def test_refresh_sem_jti_retorna_401(client):
    tokens = await _signup(client)
    claims = verificar_token(tokens["access_token"])
    legado = criar_refresh_token(
        {"sub": claims["sub"], "tenant_id": claims["tenant_id"], "type": "refresh"}
    )
    assert (await _refresh(client, legado)).status_code == 401


async def test_logout_sem_corpo_retorna_422(client):
    resp = await client.post("/api/v1/auth/logout")
    assert resp.status_code == 422
