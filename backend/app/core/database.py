"""
database.py — Engine SQLAlchemy async + session factory + Base declarativa.

Evolucao do Gerezin CRM:
- Gerezin usava psycopg2.ThreadedConnectionPool (sincrono, raw SQL)
- Aqui usamos SQLAlchemy 2.0 async com asyncpg
- Sessoes gerenciadas via async context manager (dependency do FastAPI)
- Base declarativa para models (Fase 2)

Referencia Gerezin: backend/database.py (init_db, get_db_connection, close_pools)
                    backend/deps.py (_conn)
"""

import logging

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text

from app.core.config import settings

logger = logging.getLogger(__name__)


# ─── Engine async ─────────────────────────────
# asyncpg como driver (substituindo psycopg2 do Gerezin)
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,         # True para debug de queries SQL
    pool_size=10,       # Gerezin usava 12 no pool principal
    max_overflow=5,     # Conexoes extras sob carga
    pool_pre_ping=True, # Valida conexao antes de usar (evita stale connections)
)


# ─── Session factory ──────────────────────────
# Gerezin: _conn(user) retornava um context manager sincrono
# Aqui: get_db() e um async generator que o FastAPI gerencia via Depends()
async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Evita lazy loads apos commit (comum em async)
)


def get_session_factory():
    """Dependency FastAPI: a fábrica de sessões global. Um BackgroundTask abre
    a própria sessão com ela (a sessão do request já foi fechada). Os testes
    sobrescrevem para apontar ao banco de teste."""
    return async_session


# ─── Base declarativa ─────────────────────────
# Todos os models (Fase 2) herdam desta classe
class Base(DeclarativeBase):
    pass


# ─── Dependency do FastAPI ────────────────────
# Uso nos routers:
#   async def criar_transacao(db: AsyncSession = Depends(get_db)):
#       ...
async def get_db():
    """Fornece uma sessao de banco por request.

    Equivalente ao _conn() do Gerezin, mas async e com rollback automatico.
    O FastAPI chama o yield e depois o finally (cleanup).
    """
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ─── Lifecycle helpers ────────────────────────
# Chamados no lifespan do FastAPI (main.py)
async def verificar_conexao():
    """Testa a conexao com o banco. Levanta erro se falhar."""
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
    logger.info("Conexao com o banco de dados verificada.")


async def fechar_engine():
    """Fecha o pool de conexoes (equivalente ao close_pools do Gerezin)."""
    await engine.dispose()
    logger.info("Pool de conexoes fechado.")
