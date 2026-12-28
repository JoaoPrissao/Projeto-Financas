"""
auth.py — Rotas de autenticação (/api/v1/auth).

signup/login/refresh/logout são pré-contexto de tenant e usam `get_db` (sem
tenant) + funções SECURITY DEFINER; refresh e logout consultam/gravam a lista de
refresh revogados. /me é autenticada e passa por `get_db_com_tenant`.

Limites (SEG-01, core/limitador.py): signup por IP (429 + Retry-After); o limite
do login por e-mail fica em `auth_service.autenticar`.
"""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import limitador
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
async def signup(
    dados: SignupRequest, request: Request, db: AsyncSession = Depends(get_db)
):
    # Conta todo pedido válido por IP, antes de criar (o 409 também conta).
    ip = request.client.host if request.client else "desconhecido"
    if segundos := limitador.limitador_signup.bloqueado(ip):
        raise limitador.erro_429(segundos, limitador.MSG_SIGNUP_BLOQUEADO)
    limitador.limitador_signup.registrar(ip)
    return await auth_service.registrar(
        db, dados.email, dados.senha, dados.nome
    )


@router.post("/login", response_model=TokenResponse)
async def login(dados: LoginRequest, db: AsyncSession = Depends(get_db)):
    return await auth_service.autenticar(db, dados.email, dados.senha)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(dados: RefreshRequest, db: AsyncSession = Depends(get_db)):
    return await auth_service.renovar(db, dados.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(dados: RefreshRequest, db: AsyncSession = Depends(get_db)):
    await auth_service.encerrar(db, dados.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
