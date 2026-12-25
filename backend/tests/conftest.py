"""
conftest.py — Infra de testes.

Cria um banco dedicado `financas_test_db`, roda as migrations nele e expõe
dois engines async:
  - admin_engine  -> role `financas` (superuser, bypassa RLS): monta cenário.
  - app_engine    -> role `financas_app` (RLS aplica): é o que os testes checam.

Limpa os dados entre testes (preserva as categorias globais do seed).
"""

import os

# Ambiente dos testes do bot, fixado ANTES de qualquer import de
# app.core.config (settings é singleton).
#
# Atribuição, não setdefault: o docker compose injeta o .env no container, e um
# .env com os segredos do webhook (necessários para o smoke local) venceria o
# setdefault — a suíte passaria a assinar com um segredo e a validar com outro.
# Os testes precisam ser herméticos ao ambiente da máquina.
os.environ["AMBIENTE"] = "dev"
os.environ["WHATSAPP_SIMULACAO_SECRET"] = "test-simulacao-secret"
os.environ["WHATSAPP_APP_SECRET"] = "test-app-secret"
os.environ["WHATSAPP_VERIFY_TOKEN"] = "test-verify-token"
# O handler 2b só admite eventos da origem configurada (plano 04-03-T2); os
# testes montam payloads com este phone_number_id.
os.environ["WHATSAPP_PHONE_NUMBER_ID"] = "123456"

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

ADMIN_URL = os.getenv("DATABASE_URL_ADMIN", os.getenv("DATABASE_URL"))
APP_PWD = os.getenv("APP_DB_PASSWORD", "financas_app_dev")
TEST_DB = "financas_test_db"
MIGRATION_TEST_DB = "financas_migration_test_db"

_admin = make_url(ADMIN_URL)
_test_admin = _admin.set(database=TEST_DB)
_test_app = _admin.set(
    database=TEST_DB, username="financas_app", password=APP_PWD
)
_sync_admin = _admin.set(drivername="postgresql+psycopg2")


@pytest.fixture
def banco_migracao(monkeypatch):
    """Cria uma base de migração distinta do banco recriado pela suíte."""
    if (_sync_admin.host, _sync_admin.port or 5432, _sync_admin.database) not in {
        ("db", 5432, "financas_db"),
        ("localhost", 5432, "financas_db"),
        ("127.0.0.1", 5432, "financas_db"),
        ("::1", 5432, "financas_db"),
    }:
        raise RuntimeError("O teste de migração exige o PostgreSQL local de desenvolvimento.")
    destino_admin = _sync_admin.set(database=MIGRATION_TEST_DB)
    destino_app = _test_app.set(
        database=MIGRATION_TEST_DB, drivername="postgresql+psycopg2",
    )
    controle = create_engine(
        _sync_admin.set(database="postgres"), isolation_level="AUTOCOMMIT",
    )
    admin = create_engine(destino_admin)
    app = create_engine(destino_app)

    def migrar(revisao):
        assert destino_admin.database == MIGRATION_TEST_DB != TEST_DB
        cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
        with monkeypatch.context() as ambiente:
            ambiente.setenv(
                "DATABASE_URL_ADMIN", destino_admin.render_as_string(hide_password=False),
            )
            command.upgrade(cfg, revisao)

    try:
        with controle.connect() as db:
            db.exec_driver_sql(f"DROP DATABASE IF EXISTS {MIGRATION_TEST_DB}")
            db.exec_driver_sql(f"CREATE DATABASE {MIGRATION_TEST_DB}")
        yield admin, app, migrar
    finally:
        admin.dispose()
        app.dispose()
        with controle.connect() as db:
            db.exec_driver_sql(f"DROP DATABASE IF EXISTS {MIGRATION_TEST_DB}")
        controle.dispose()


@pytest.fixture(scope="session", autouse=True)
def _setup_test_db():
    # Cria (ou recria) o banco de teste.
    eng = create_engine(
        _sync_admin.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    with eng.connect() as c:
        c.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :db AND pid <> pg_backend_pid()"
            ),
            {"db": TEST_DB},
        )
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB}"))
        c.execute(text(f"CREATE DATABASE {TEST_DB}"))
    eng.dispose()

    # Garante o role da app (idempotente — roles são globais ao cluster).
    eng2 = create_engine(
        _sync_admin.set(database=TEST_DB), isolation_level="AUTOCOMMIT"
    )
    with eng2.connect() as c:
        c.execute(
            text(
                "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles "
                "WHERE rolname='financas_app') THEN "
                f"CREATE ROLE financas_app LOGIN PASSWORD '{APP_PWD}'; "
                "END IF; END $$;"
            )
        )
    eng2.dispose()

    # Roda as migrations no banco de teste (env.py lê DATABASE_URL_ADMIN).
    # NB: str(URL) mascara a senha como "***" desde SQLAlchemy 1.4+; precisa
    # de render_as_string(hide_password=False) para manter a senha real.
    os.environ["DATABASE_URL_ADMIN"] = _test_admin.render_as_string(
        hide_password=False
    )
    cfg = Config(
        os.path.join(os.path.dirname(__file__), "..", "alembic.ini")
    )
    command.upgrade(cfg, "head")
    yield


@pytest_asyncio.fixture
async def admin_engine():
    # Escopo de função (padrão): cada teste tem seu engine no seu event loop
    # — evita conflitos de loop do pytest-asyncio com fixtures async.
    eng = create_async_engine(_test_admin.render_as_string(hide_password=False))
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def app_engine():
    eng = create_async_engine(_test_app.render_as_string(hide_password=False))
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _limpa_dados(admin_engine):
    """Zera dados entre testes; mantém categorias globais (tenant_id NULL)."""
    yield
    async with admin_engine.begin() as c:
        for tabela in [
            "whatsapp_outbox", "whatsapp_inbox", "mensagens_whatsapp_processadas",
            "whatsapp_remetentes",
            "conversas_bot", "codigos_pareamento", "canais_whatsapp",
            "transacoes", "faturas", "orcamentos", "parcelamentos",
            "recorrencias", "contas",
        ]:
            await c.execute(text(f"DELETE FROM {tabela}"))
        await c.execute(text("DELETE FROM categorias WHERE tenant_id IS NOT NULL"))
        await c.execute(text("DELETE FROM usuarios"))
        await c.execute(text("DELETE FROM tenants"))


@pytest.fixture(autouse=True)
def _zera_limitadores():
    """Os limitadores de login/signup são globais do módulo; os testes fazem
    centenas de signups do mesmo IP, então cada teste começa e termina zerado."""
    from app.core import limitador

    limitador.limitador_login.limpar()
    limitador.limitador_signup.limpar()
    yield
    limitador.limitador_login.limpar()
    limitador.limitador_signup.limpar()


@pytest_asyncio.fixture
async def client(app_engine):
    """AsyncClient sobre o app FastAPI real, com o banco apontado para
    `financas_test_db` no role restrito `financas_app` (RLS ativa).

    Sobrescreve só a fonte de sessão (`get_db`) — a dependency de tenant e todo
    o fluxo de auth rodam de verdade contra o banco de teste. O lifespan do app
    não dispara com ASGITransport, então o engine global (produção) nunca conecta.
    """
    from httpx import ASGITransport, AsyncClient

    from app.core.database import get_db
    from app.main import app

    test_sessionmaker = async_sessionmaker(app_engine, expire_on_commit=False)

    async def _get_db_teste():
        async with test_sessionmaker() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = _get_db_teste
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test"
    ) as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def usuario(client):
    """Cria um usuário via signup e devolve headers prontos + ids.

    `tenant_id`/`user_id` permitem montar cenário para esse tenant via
    `admin_engine` (que bypassa RLS) nos testes de endpoints de negócio.
    """
    import uuid as _uuid

    from app.core.security import verificar_token

    resp = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": "fixture@ex.com",
            "senha": "senha-forte-123",
            "nome": "Fixture",
        },
    )
    assert resp.status_code == 201, resp.text
    tokens = resp.json()
    payload = verificar_token(tokens["access_token"])
    return {
        "headers": {"Authorization": f"Bearer {tokens['access_token']}"},
        "user_id": _uuid.UUID(payload["sub"]),
        "tenant_id": _uuid.UUID(payload["tenant_id"]),
        "tokens": tokens,
    }
