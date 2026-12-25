"""Cabeçalhos de segurança do backend e validação do CORS (SEG-01)."""

import os

import httpx
import pytest
from fastapi import FastAPI, Response

from app.core.cabecalhos import CabecalhosSeguranca
from app.core.config import Settings, settings

CSP_API = "default-src 'none'; frame-ancestors 'none'"
LOGIN_ERRADO = {"email": "x@y.com", "senha": "errada123"}


def _confere_basicos(resp):
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "no-referrer"
    assert resp.headers["content-security-policy"] == CSP_API


async def test_api_tem_cabecalhos_basicos(client):
    _confere_basicos(await client.get("/health"))
    resp = await client.post("/api/v1/auth/login", json=LOGIN_ERRADO)
    assert resp.status_code == 401
    _confere_basicos(resp)


async def test_api_sem_cache(client):
    resp = await client.post("/api/v1/auth/login", json=LOGIN_ERRADO)
    assert resp.headers["cache-control"] == "no-store"
    health = await client.get("/health")
    assert health.headers.get("cache-control") != "no-store"


async def test_docs_sem_csp(client):
    resp = await client.get("/docs")
    assert resp.status_code == 200
    assert "content-security-policy" not in resp.headers
    assert resp.headers["x-content-type-options"] == "nosniff"


async def test_sem_hsts_fora_de_prod(client):
    resp = await client.get("/health")
    assert "strict-transport-security" not in resp.headers


async def test_hsts_quando_ligado_e_nao_sobrescreve():
    mini = FastAPI()
    mini.add_middleware(CabecalhosSeguranca, hsts=True)

    @mini.get("/api/x")
    async def rota():
        return Response(content="ok", headers={"Cache-Control": "max-age=60"})

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mini), base_url="http://test"
    ) as ac:
        resp = await ac.get("/api/x")
    assert resp.headers["strict-transport-security"] == (
        "max-age=31536000; includeSubDomains"
    )
    assert resp.headers["cache-control"] == "max-age=60"
    assert resp.headers["x-frame-options"] == "DENY"


async def test_cors_origem_permitida_e_negada(client):
    if not settings.CORS_ORIGINS:
        pytest.skip("CORS_ORIGINS vazia neste ambiente.")
    origem = settings.CORS_ORIGINS[0]
    pedido = {"Access-Control-Request-Method": "POST"}
    ok = await client.options(
        "/api/v1/auth/login", headers={"Origin": origem, **pedido}
    )
    assert ok.headers.get("access-control-allow-origin") == origem
    negada = await client.options(
        "/api/v1/auth/login",
        headers={"Origin": "https://nao-permitida.invalid", **pedido},
    )
    assert "access-control-allow-origin" not in negada.headers


def _env_limpo(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        os.getenv("DATABASE_URL") or "postgresql+asyncpg://u:p@localhost:5432/db",
    )
    monkeypatch.setenv("SECRET_KEY", os.getenv("SECRET_KEY") or "segredo-de-teste")


def test_cors_config_valida(monkeypatch):
    _env_limpo(monkeypatch)
    monkeypatch.setenv(
        "CORS_ORIGINS",
        " http://localhost:3000 , https://app.exemplo.com.br:8443 ,",
    )
    assert Settings().CORS_ORIGINS == [
        "http://localhost:3000",
        "https://app.exemplo.com.br:8443",
    ]
    monkeypatch.setenv("CORS_ORIGINS", "")
    assert Settings().CORS_ORIGINS == []


@pytest.mark.parametrize(
    "bruto",
    [
        "*",
        "http://a.com,*",
        "localhost:3000",
        "ftp://a.com",
        "https://a.com/",
        "https://a.com/app",
        "https://a.com?x=1",
    ],
)
def test_cors_config_recusa(monkeypatch, bruto):
    _env_limpo(monkeypatch)
    monkeypatch.setenv("CORS_ORIGINS", bruto)
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        Settings()
