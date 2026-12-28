"""Limites de tentativa no login (por e-mail) e no signup (por IP) — SEG-01."""

import asyncio
import os

import pytest

from app.core import limitador
from app.core.config import Settings
from app.services import auth_service

MSG_LOGIN = "Muitas tentativas de login. Tente novamente mais tarde."
MSG_SIGNUP = "Muitos cadastros a partir deste endereço. Tente novamente mais tarde."
SENHA = "senha-forte-123"


async def _signup(client, email="user@ex.com"):
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": email, "senha": SENHA, "nome": "User"},
    )
    assert resp.status_code == 201, resp.text


async def _login(client, email, senha):
    return await client.post(
        "/api/v1/auth/login", json={"email": email, "senha": senha}
    )


async def _falhar(client, email, vezes):
    for _ in range(vezes):
        resp = await _login(client, email, "senha-errada-999")
        assert resp.status_code == 401, resp.text


async def test_login_bloqueia_apos_cinco_falhas(client):
    await _signup(client)
    await _falhar(client, "user@ex.com", 5)
    resp = await _login(client, "user@ex.com", SENHA)
    assert resp.status_code == 429
    assert resp.json()["detail"] == MSG_LOGIN
    assert 1 <= int(resp.headers["retry-after"]) <= 900


async def test_login_bloqueado_nao_roda_bcrypt(client, monkeypatch):
    await _signup(client)
    await _falhar(client, "user@ex.com", 5)

    chamadas = []

    def espiao(*args, **kwargs):
        chamadas.append(args)
        return True

    monkeypatch.setattr(auth_service, "verificar_senha", espiao)
    resp = await _login(client, "user@ex.com", SENHA)
    assert resp.status_code == 429
    assert chamadas == []


async def test_login_simultaneo_nao_passa_do_limite(client):
    await _signup(client)
    respostas = await asyncio.gather(
        *(_login(client, "user@ex.com", "senha-errada-999") for _ in range(20))
    )
    codigos = [r.status_code for r in respostas]
    assert codigos.count(401) == 5
    assert codigos.count(429) == 15


async def test_login_email_normalizado(client):
    await _signup(client, "fulano@email.com")
    await _falhar(client, "  Fulano@Email.com ", 5)
    resp = await _login(client, "fulano@email.com", SENHA)
    assert resp.status_code == 429


async def test_login_email_inexistente_bloqueia_igual(client):
    await _falhar(client, "ninguem@ex.com", 5)
    resp = await _login(client, "ninguem@ex.com", SENHA)
    assert resp.status_code == 429
    assert resp.json()["detail"] == MSG_LOGIN


async def test_login_certo_zera_contagem(client):
    await _signup(client)
    await _falhar(client, "user@ex.com", 4)
    assert (await _login(client, "user@ex.com", SENHA)).status_code == 200
    await _falhar(client, "user@ex.com", 4)
    assert (await _login(client, "user@ex.com", SENHA)).status_code == 200


async def test_login_outro_email_nao_afetado(client):
    await _signup(client, "a@ex.com")
    await _signup(client, "b@ex.com")
    await _falhar(client, "a@ex.com", 5)
    assert (await _login(client, "a@ex.com", SENHA)).status_code == 429
    assert (await _login(client, "b@ex.com", SENHA)).status_code == 200


async def test_login_libera_depois_da_janela(client, monkeypatch):
    agora = [1000.0]
    monkeypatch.setattr(limitador.limitador_login, "relogio", lambda: agora[0])
    await _signup(client)
    await _falhar(client, "user@ex.com", 5)
    assert (await _login(client, "user@ex.com", SENHA)).status_code == 429
    agora[0] += 901
    assert (await _login(client, "user@ex.com", SENHA)).status_code == 200


async def test_signup_bloqueia_por_ip(client, monkeypatch):
    monkeypatch.setattr(limitador.limitador_signup, "limite", 2)
    await _signup(client, "s1@ex.com")
    await _signup(client, "s2@ex.com")
    resp = await client.post(
        "/api/v1/auth/signup",
        json={"email": "s3@ex.com", "senha": SENHA, "nome": "S3"},
    )
    assert resp.status_code == 429
    assert resp.json()["detail"] == MSG_SIGNUP
    assert int(resp.headers["retry-after"]) >= 1


def _preparar_env_limpo(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        os.getenv("DATABASE_URL") or "postgresql+asyncpg://u:p@localhost:5432/db",
    )
    monkeypatch.setenv("SECRET_KEY", os.getenv("SECRET_KEY") or "segredo-de-teste")
    for nome in (
        "LIMITE_LOGIN_FALHAS",
        "LIMITE_LOGIN_JANELA_SEGUNDOS",
        "LIMITE_SIGNUP_POR_IP",
        "LIMITE_SIGNUP_JANELA_SEGUNDOS",
    ):
        monkeypatch.delenv(nome, raising=False)


def test_config_limites_padrao_e_fail_fast(monkeypatch):
    _preparar_env_limpo(monkeypatch)
    cfg = Settings()
    assert cfg.LIMITE_LOGIN_FALHAS == 5
    assert cfg.LIMITE_LOGIN_JANELA_SEGUNDOS == 900
    assert cfg.LIMITE_SIGNUP_POR_IP == 10
    assert cfg.LIMITE_SIGNUP_JANELA_SEGUNDOS == 3600

    for nome in (
        "LIMITE_LOGIN_FALHAS",
        "LIMITE_LOGIN_JANELA_SEGUNDOS",
        "LIMITE_SIGNUP_POR_IP",
        "LIMITE_SIGNUP_JANELA_SEGUNDOS",
    ):
        with monkeypatch.context() as m:
            m.setenv(nome, "0")
            with pytest.raises(RuntimeError, match=nome):
                Settings()
