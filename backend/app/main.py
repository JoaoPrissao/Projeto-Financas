"""
main.py — FastAPI application + lifespan.

Evolucao do Gerezin CRM:
- Gerezin: init_db + migrate_db no lifespan (DDL + migrations manuais)
- Aqui: verificar_conexao no lifespan (Alembic cuida das migrations)
- Gerezin: SecurityHeadersMiddleware + GZip + CORS
- Aqui: CORS (origens validadas no startup) + cabeçalhos de segurança em ASGI
  puro (core/cabecalhos.py); GZip não entra

Referencia Gerezin: backend/main.py
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import auth as auth_router
from app.api.v1 import categorias as categorias_router
from app.api.v1 import contas as contas_router
from app.api.v1 import dashboard as dashboard_router
from app.api.v1 import orcamentos as orcamentos_router
from app.api.v1 import relatorios as relatorios_router
from app.api.v1 import tags as tags_router
from app.api.v1 import transacoes as transacoes_router
from app.api.v1 import whatsapp as whatsapp_router
from app.api.v1 import whatsapp_webhook as whatsapp_webhook_router
from app.core.cabecalhos import CabecalhosSeguranca
from app.core.config import settings
from app.core.database import verificar_conexao, fechar_engine

# Configura logging basico
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# ─── Lifespan ─────────────────────────────────
# Gerezin: init_db() + migrate_db() + init_demo_db() + migrate_demo_db()
# Aqui: so verifica conexao — Alembic gerencia o schema
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup e shutdown da aplicacao.

    Startup: verifica se o banco esta acessivel.
    Shutdown: fecha o pool de conexoes (igual close_pools do Gerezin).
    """
    logger.info("Iniciando Projeto Financas...")
    await verificar_conexao()
    logger.info("Projeto Financas pronto.")
    yield
    logger.info("Encerrando Projeto Financas...")
    await fechar_engine()


# ─── App ──────────────────────────────────────
app = FastAPI(
    title="Projeto Financas",
    description="SaaS de controle de despesas e financas pessoais",
    version="0.1.0",
    lifespan=lifespan,
)


# ─── Middlewares ──────────────────────────────
# CORS — mesmo padrao do Gerezin, mas origens vem do .env
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)
# Registrado depois do CORS: fica por fora, então o preflight também recebe.
app.add_middleware(CabecalhosSeguranca, hsts=settings.AMBIENTE == "prod")


# ─── Rotas base ───────────────────────────────
@app.get("/health")
async def health_check():
    """Health check — verifica se a API esta respondendo.

    Gerezin fazia SELECT 1 no banco; aqui simplificamos para
    retorno direto (o lifespan ja valida a conexao no startup).
    """
    return {"status": "ok"}


# ─── Routers (Fase 3) ─────────────────────────
app.include_router(
    auth_router.router, prefix="/api/v1/auth", tags=["auth"]
)
app.include_router(
    categorias_router.router, prefix="/api/v1/categorias", tags=["categorias"]
)
app.include_router(
    contas_router.router, prefix="/api/v1/contas", tags=["contas"]
)
app.include_router(
    transacoes_router.router, prefix="/api/v1/transacoes", tags=["transacoes"]
)
app.include_router(
    dashboard_router.router, prefix="/api/v1/dashboard", tags=["dashboard"]
)
app.include_router(
    orcamentos_router.router, prefix="/api/v1/orcamentos", tags=["orcamentos"]
)
app.include_router(
    relatorios_router.router, prefix="/api/v1/relatorios", tags=["relatorios"]
)
app.include_router(
    tags_router.router, prefix="/api/v1/tags", tags=["tags"]
)
app.include_router(
    whatsapp_router.router, prefix="/api/v1/whatsapp", tags=["whatsapp"]
)
app.include_router(
    whatsapp_webhook_router.router, prefix="/api/v1/whatsapp", tags=["whatsapp"]
)
