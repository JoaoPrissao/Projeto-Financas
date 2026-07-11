"""
env.py — Configuracao do Alembic para rodar migrations com SQLAlchemy async.

Este arquivo e executado pelo Alembic (nao pelo FastAPI). Ele precisa:
1. Carregar a DATABASE_URL do .env
2. Importar Base.metadata (para o autogenerate funcionar)
3. Configurar o engine async
"""

import asyncio
import os
import sys
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

# Adiciona o diretorio do backend ao path para imports funcionarem
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Carrega .env do diretorio raiz do projeto (um nivel acima do backend)
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", ".env"))

# Importa o Base com todos os models registrados
# Na Fase 2, cada model importado aqui sera detectado pelo autogenerate
from app.core.database import Base
import app.models  # noqa: F401 — registra todos os models em Base.metadata

# ─── Configuracao do Alembic ──────────────────
config = context.config

# Configura logging do alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata dos models — o autogenerate compara isso com o banco
target_metadata = Base.metadata

# Seta a URL do banco a partir do .env (sobrescreve o alembic.ini)
# Migrations rodam como dono do banco (cria roles, tabelas, policies).
database_url = os.getenv("DATABASE_URL_ADMIN", os.getenv("DATABASE_URL", ""))
# Alembic precisa do driver sincrono (psycopg2), nao o async (asyncpg)
# Troca asyncpg -> psycopg2 para o Alembic conseguir conectar
sync_url = database_url.replace("+asyncpg", "")
config.set_main_option("sqlalchemy.url", sync_url)


def run_migrations_offline() -> None:
    """Gera SQL sem conectar ao banco (para review antes de aplicar)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Conecta ao banco e aplica as migrations."""
    connectable = context.config.attributes.get("connection", None)

    if connectable is None:
        from sqlalchemy import create_engine
        connectable = create_engine(
            config.get_main_option("sqlalchemy.url"),
            poolclass=pool.NullPool,
        )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
