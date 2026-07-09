"""
conftest.py — Infra de testes.

Cria um banco dedicado `financas_test_db`, roda as migrations nele e expõe
dois engines async:
  - admin_engine  -> role `financas` (superuser, bypassa RLS): monta cenário.
  - app_engine    -> role `financas_app` (RLS aplica): é o que os testes checam.

Limpa os dados entre testes (preserva as categorias globais do seed).
"""

import os

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

ADMIN_URL = os.getenv("DATABASE_URL_ADMIN", os.getenv("DATABASE_URL"))
APP_PWD = os.getenv("APP_DB_PASSWORD", "financas_app_dev")
TEST_DB = "financas_test_db"

_admin = make_url(ADMIN_URL)
_test_admin = _admin.set(database=TEST_DB)
_test_app = _admin.set(
    database=TEST_DB, username="financas_app", password=APP_PWD
)
_sync_admin = _admin.set(drivername="postgresql+psycopg2")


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
            "transacoes", "faturas", "orcamentos", "parcelamentos",
            "recorrencias", "contas",
        ]:
            await c.execute(text(f"DELETE FROM {tabela}"))
        await c.execute(text("DELETE FROM categorias WHERE tenant_id IS NOT NULL"))
        await c.execute(text("DELETE FROM usuarios"))
        await c.execute(text("DELETE FROM tenants"))
