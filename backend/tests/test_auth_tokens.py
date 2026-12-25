"""Tokens recusados e usuário inativo (QUAL-01, lacunas medidas no 06-05).

Cobre os ramos de recusa de `security.verificar_token`/`obter_usuario_atual`
que nenhum outro teste exercita (expirado, outra chave, `alg: none`, malformado,
sem `tenant_id`, refresh expirado) e o 403 de usuário inativo, tanto no login
quanto nas rotas autenticadas. Cada caso confere o `detail` exato: um 401 por
falta de header também seria 401, mas com outra mensagem.
"""

import uuid
from datetime import timedelta

import jwt
from sqlalchemy import text

from app.core.config import settings
from app.core.security import criar_token

SENHA = "senha-forte-123"


async def _signup(client, email="tok@ex.com"):
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "senha": SENHA, "nome": "Tok"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _claims(tokens: dict) -> dict:
    """`sub` e `tenant_id` do usuário recém-criado, sem validar a assinatura."""
    payload = jwt.decode(
        tokens["access_token"], options={"verify_signature": False}
    )
    return {"sub": payload["sub"], "tenant_id": payload["tenant_id"]}


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _desativa(admin_engine, email: str):
    async with admin_engine.begin() as c:
        await c.execute(
            text("UPDATE usuarios SET ativo = false WHERE email = :e"),
            {"e": email},
        )


async def test_me_token_expirado_retorna_401(client):
    claims = _claims(await _signup(client))
    token = criar_token({**claims, "type": "access"}, timedelta(seconds=-5))
    resp = await client.get("/api/v1/auth/me", headers=_bearer(token))
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token expirado. Utilize o refresh token para renovar."


async def test_me_token_outra_chave_retorna_401(client):
    claims = _claims(await _signup(client))
    token = jwt.encode(
        {**claims, "type": "access"},
        "outra-chave-qualquer-com-32-bytes-ok",
        algorithm=settings.ALGORITHM,
    )
    resp = await client.get("/api/v1/auth/me", headers=_bearer(token))
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token invalido."


async def test_me_token_alg_none_retorna_401(client):
    claims = _claims(await _signup(client))
    token = jwt.encode({**claims, "type": "access"}, None, algorithm="none")
    resp = await client.get("/api/v1/auth/me", headers=_bearer(token))
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token invalido."


async def test_me_token_malformado_retorna_401(client):
    resp = await client.get("/api/v1/auth/me", headers=_bearer("abc.def"))
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token invalido."


async def test_me_token_sem_tenant_retorna_401(client):
    claims = _claims(await _signup(client))
    token = criar_token(
        {"sub": claims["sub"], "type": "access"}, timedelta(minutes=5)
    )
    resp = await client.get("/api/v1/auth/me", headers=_bearer(token))
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token invalido — sem identificacao de usuario."


async def test_refresh_expirado_retorna_401(client):
    claims = _claims(await _signup(client))
    token = criar_token(
        {**claims, "type": "refresh", "jti": str(uuid.uuid4())},
        timedelta(seconds=-5),
    )
    resp = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": token}
    )
    assert resp.status_code == 401, resp.text


async def test_login_usuario_inativo_retorna_403(client, admin_engine):
    await _signup(client, email="inativo@ex.com")
    await _desativa(admin_engine, "inativo@ex.com")
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "inativo@ex.com", "senha": SENHA},
    )
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == "Usuário inativo."


async def test_inativo_nao_conta_no_limite_de_login(client, admin_engine):
    await _signup(client, email="inativo2@ex.com")
    await _desativa(admin_engine, "inativo2@ex.com")
    statuses = []
    for _ in range(6):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "inativo2@ex.com", "senha": SENHA},
        )
        statuses.append(resp.status_code)
    assert statuses == [403] * 6


async def test_rota_autenticada_usuario_inativo_retorna_403(client, admin_engine):
    tokens = await _signup(client, email="inativo3@ex.com")
    await _desativa(admin_engine, "inativo3@ex.com")
    resp = await client.get(
        "/api/v1/contas", headers=_bearer(tokens["access_token"])
    )
    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == "Usuário inativo."


def _refresh(claims: dict) -> str:
    """Refresh assinado de verdade, com `jti` novo (não revogado)."""
    return criar_token(
        {**claims, "type": "refresh", "jti": str(uuid.uuid4())},
        timedelta(minutes=5),
    )


async def _renova(client, refresh_token: str):
    return await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": refresh_token}
    )


async def test_refresh_usuario_ativo_renova(client):
    tokens = await _signup(client, email="ativo-refresh@ex.com")
    resp = await _renova(client, tokens["refresh_token"])
    assert resp.status_code == 200, resp.text
    assert resp.json()["access_token"]


async def test_refresh_usuario_desativado_retorna_401(client, admin_engine):
    tokens = await _signup(client, email="inativo-refresh@ex.com")
    await _desativa(admin_engine, "inativo-refresh@ex.com")
    resp = await _renova(client, tokens["refresh_token"])
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token de refresh inválido."


async def test_refresh_usuario_inexistente_retorna_401(client):
    claims = _claims(await _signup(client, email="inexistente-refresh@ex.com"))
    token = _refresh({"sub": str(uuid.uuid4()), "tenant_id": claims["tenant_id"]})
    resp = await _renova(client, token)
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token de refresh inválido."


async def test_refresh_usuario_de_outro_tenant_retorna_401(client):
    a = _claims(await _signup(client, email="tenant-a-refresh@ex.com"))
    b = _claims(await _signup(client, email="tenant-b-refresh@ex.com"))
    token = _refresh({"sub": a["sub"], "tenant_id": b["tenant_id"]})
    resp = await _renova(client, token)
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token de refresh inválido."


async def test_refresh_tenant_que_nao_e_uuid_retorna_401(client):
    claims = _claims(await _signup(client, email="tenant-ruim-refresh@ex.com"))
    token = _refresh({"sub": claims["sub"], "tenant_id": "nao-e-uuid"})
    resp = await _renova(client, token)
    assert resp.status_code == 401, resp.text
    assert resp.json()["detail"] == "Token inválido."
