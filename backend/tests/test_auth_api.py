"""Testes dos endpoints de auth (signup/login/refresh/me).

Exercitam o app FastAPI real contra o banco de teste no role `financas_app`
(RLS ativa), via a fixture `client`.
"""

import uuid

from app.core.security import criar_access_token, criar_refresh_token, verificar_token


async def _signup(client, email="user@ex.com", senha="senha-forte-123", nome="User"):
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "senha": senha, "nome": nome},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_signup_cria_conta_e_retorna_tokens(client):
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": "novo@ex.com", "senha": "senha-forte-123", "nome": "Novo"},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["refresh_token"]


async def test_signup_email_duplicado_retorna_409(client):
    payload = {"email": "dup@ex.com", "senha": "senha-forte-123", "nome": "Dup"}
    r1 = await client.post("/api/v1/auth/signup", json=payload)
    assert r1.status_code == 201, r1.text
    r2 = await client.post("/api/v1/auth/signup", json=payload)
    assert r2.status_code == 409, r2.text


async def test_login_valido_retorna_tokens(client):
    await _signup(client, email="login@ex.com")
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "login@ex.com", "senha": "senha-forte-123"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["access_token"]


async def test_login_email_normalizado(client):
    """Signup grava lowercase; login com MAIÚSCULAS/espaços deve autenticar."""
    await _signup(client, email="caseuser@ex.com")
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "  CaseUser@Ex.com  ", "senha": "senha-forte-123"},
    )
    assert resp.status_code == 200, resp.text


async def test_login_senha_errada_retorna_401(client):
    await _signup(client, email="senha@ex.com")
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "senha@ex.com", "senha": "errada-total"},
    )
    assert resp.status_code == 401, resp.text


async def test_login_email_inexistente_retorna_401(client):
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "naoexiste@ex.com", "senha": "qualquer-coisa"},
    )
    assert resp.status_code == 401, resp.text


async def test_login_email_inexistente_ainda_verifica_senha(client, monkeypatch):
    """Anti-enumeração por timing: login com email inexistente também roda a
    verificação de senha (contra um hash dummy). Sem isso, a ausência do custo
    do bcrypt vazaria por tempo quais emails existem."""
    from app.services import auth_service

    chamadas = []
    original = auth_service.verificar_senha

    def _spy(senha, hash_):
        chamadas.append(hash_)
        return original(senha, hash_)

    monkeypatch.setattr(auth_service, "verificar_senha", _spy)
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "fantasma@ex.com", "senha": "qualquer-senha"},
    )
    assert resp.status_code == 401, resp.text
    assert len(chamadas) == 1, "verificar_senha deve rodar mesmo sem usuário"


async def test_me_retorna_dados_do_usuario(client):
    tokens = await _signup(client, email="me@ex.com", nome="Fulano")
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["email"] == "me@ex.com"
    assert body["nome"] == "Fulano"
    assert body["papel"] == "dono"
    assert body["tenant_id"]


async def test_me_sem_token_retorna_401(client):
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401, resp.text


async def test_me_com_refresh_token_retorna_401(client):
    """Refresh token não autentica requests (só type=access)."""
    tokens = await _signup(client, email="rt@ex.com")
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )
    assert resp.status_code == 401, resp.text


async def test_me_com_tenant_inconsistente_retorna_401(client):
    """Defesa em profundidade: token assinado mas com tenant_id que não bate
    com o user_id -> o RLS não acha o usuário no tenant setado -> 401."""
    tokens = await _signup(client, email="cross@ex.com")
    user_id = verificar_token(tokens["access_token"])["sub"]
    token_forjado = criar_access_token(
        {"sub": user_id, "tenant_id": str(uuid.uuid4()), "type": "access"}
    )
    resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_forjado}"},
    )
    assert resp.status_code == 401, resp.text


async def test_refresh_gera_novos_tokens(client):
    tokens = await _signup(client, email="refresh@ex.com")
    resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["access_token"]


async def test_refresh_com_access_token_retorna_401(client):
    """Access token não serve para renovar (só type=refresh)."""
    tokens = await _signup(client, email="ra@ex.com")
    resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["access_token"]},
    )
    assert resp.status_code == 401, resp.text
