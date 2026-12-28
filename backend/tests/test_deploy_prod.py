"""Imagem de produção do backend e IP real atrás do proxy (OPS-02, 06-06).

O compose de produção não roda aqui. O que se prova é (1) o comportamento do
limite de signup quando o app fica atrás do `ProxyHeadersMiddleware` do uvicorn
confiando só no IP do proxy, e (2) o texto do `Dockerfile.prod` e do
`.dockerignore`, que não têm árbitro de build.
"""

from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.core import limitador

# Igual ao `ipv4_address` do caddy em deploy/docker-compose.prod.yml.
IP_PROXY = "172.30.0.10"

BACKEND = Path(__file__).resolve().parents[1]


@pytest_asyncio.fixture
async def cliente_pelo_proxy(app_engine):
    """Fábrica `abrir(ip_origem)`: cliente HTTP cujo socket vem de `ip_origem`,
    com o app atrás do ProxyHeadersMiddleware que só confia em IP_PROXY."""
    from app.core.database import get_db
    from app.main import app

    sessoes = async_sessionmaker(app_engine, expire_on_commit=False)

    async def _get_db_teste():
        async with sessoes() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = _get_db_teste
    abertos: list[AsyncClient] = []

    def abrir(ip_origem: str) -> AsyncClient:
        transport = ASGITransport(
            app=ProxyHeadersMiddleware(app, trusted_hosts=IP_PROXY),
            client=(ip_origem, 50000),
        )
        cliente = AsyncClient(transport=transport, base_url="http://test")
        abertos.append(cliente)
        return cliente

    yield abrir
    for cliente in abertos:
        await cliente.aclose()
    app.dependency_overrides.clear()


async def _signup(cliente, email, xff):
    return await cliente.post(
        "/api/v1/auth/signup",
        json={"email": email, "senha": "senha-forte-123", "nome": "Proxy"},
        headers={"X-Forwarded-For": xff},
    )


async def test_signup_conta_pelo_ip_real_atras_do_proxy(
    cliente_pelo_proxy, monkeypatch
):
    monkeypatch.setattr(limitador.limitador_signup, "limite", 2)
    cliente = cliente_pelo_proxy(IP_PROXY)

    assert (await _signup(cliente, "p1@ex.com", "203.0.113.1")).status_code == 201
    assert (await _signup(cliente, "p2@ex.com", "203.0.113.1")).status_code == 201
    assert (await _signup(cliente, "p3@ex.com", "203.0.113.1")).status_code == 429
    # Outro cliente real, pelo mesmo proxy, tem o próprio balde.
    assert (await _signup(cliente, "p4@ex.com", "203.0.113.2")).status_code == 201


async def test_xff_de_quem_nao_e_o_proxy_e_ignorado(
    cliente_pelo_proxy, monkeypatch
):
    monkeypatch.setattr(limitador.limitador_signup, "limite", 2)
    cliente = cliente_pelo_proxy("198.51.100.7")

    # Trocar o XFF a cada pedido não muda o balde: todos contam para 198.51.100.7.
    assert (await _signup(cliente, "x1@ex.com", "203.0.113.1")).status_code == 201
    assert (await _signup(cliente, "x2@ex.com", "203.0.113.2")).status_code == 201
    assert (await _signup(cliente, "x3@ex.com", "203.0.113.3")).status_code == 429


def _linhas(caminho: Path) -> list[str]:
    return [linha.strip() for linha in caminho.read_text(encoding="utf-8").splitlines()]


def test_dockerfile_prod():
    linhas = _linhas(BACKEND / "Dockerfile.prod")
    texto = "\n".join(linhas)

    cmd = next(linha for linha in linhas if linha.startswith("CMD ["))
    for trecho in ('"--workers", "1"', '"--proxy-headers"', '"--no-access-log"'):
        assert trecho in cmd
    assert "--reload" not in texto

    ultimo_copy = max(i for i, linha in enumerate(linhas) if linha.startswith("COPY "))
    assert "USER app" in linhas[ultimo_copy + 1 :]


@pytest.mark.parametrize(
    "linha", [".env", ".env.*", "__pycache__/", ".pytest_cache/", ".ruff_cache/"]
)
def test_dockerignore_exclui_segredos_e_cache(linha):
    assert linha in _linhas(BACKEND / ".dockerignore")
