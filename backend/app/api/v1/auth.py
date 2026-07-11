"""
auth.py — Rotas de autenticação (/api/v1/auth).

signup/login/refresh são pré-contexto de tenant e usam `get_db` (sem tenant) +
funções SECURITY DEFINER. /me é autenticada e passa por `get_db_com_tenant`.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_db_com_tenant
from app.core.security import obter_usuario_atual
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    SignupRequest,
    TokenResponse,
    UsuarioResponse,
)
from app.services import auth_service

router = APIRouter()


@router.post(
    "/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED
)
async def signup(dados: SignupRequest, db: AsyncSession = Depends(get_db)):
    return await auth_service.registrar(
        db, dados.email, dados.senha, dados.nome
    )


@router.post("/login", response_model=TokenResponse)
async def login(dados: LoginRequest, db: AsyncSession = Depends(get_db)):
    return await auth_service.autenticar(db, dados.email, dados.senha)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(dados: RefreshRequest):
    return auth_service.renovar(dados.refresh_token)


@router.get("/me", response_model=UsuarioResponse)
async def me(
    usuario: dict = Depends(obter_usuario_atual),
    db: AsyncSession = Depends(get_db_com_tenant),
):
    res = await db.execute(
        text(
            "SELECT id, email, nome, papel, tenant_id "
            "FROM usuarios WHERE id = :id"
        ),
        {"id": usuario["user_id"]},
    )
    return res.fetchone()
