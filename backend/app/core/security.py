"""
security.py — Autenticacao JWT (access + refresh tokens) e hashing de senhas.

Evolucao do Gerezin CRM:
- Gerezin tinha token unico de 24h, sem refresh
- Aqui: access token curto (30min) + refresh token longo (7 dias)
- Gerezin tinha usuarios hardcoded em env vars
- Aqui: usuarios virao do banco (Fase 2/3), por enquanto sem autenticacao real
- Hash de senha mantido com bcrypt (passlib), mesmo padrao do Gerezin

Referencia Gerezin: backend/security.py (create_access_token, get_current_user,
                    pwd_context, oauth2_scheme, autenticar_usuario)
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext

from app.core.config import settings

logger = logging.getLogger(__name__)


# ─── Hashing de senhas ────────────────────────
# Mesmo padrao do Gerezin: bcrypt via passlib
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def verificar_senha(senha_plana: str, senha_hash: str) -> bool:
    """Verifica se a senha plana bate com o hash armazenado."""
    return pwd_context.verify(senha_plana, senha_hash)


def gerar_hash_senha(senha: str) -> str:
    """Gera hash bcrypt de uma senha."""
    return pwd_context.hash(senha)


# ─── JWT ──────────────────────────────────────
# Evolucao do Gerezin: access + refresh tokens (antes era so 1 token de 24h)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/auth/login")


def criar_token(dados: dict[str, Any], expira_em: timedelta) -> str:
    """Cria um token JWT com payload customizado e expiracao.

    Gerezin tinha so create_access_token com expiracao fixa de 1440min.
    Aqui a funcao e generica — serve para access e refresh tokens.
    """
    payload = dados.copy()
    payload["exp"] = datetime.now(timezone.utc) + expira_em
    payload["iat"] = datetime.now(timezone.utc)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def criar_access_token(dados: dict[str, Any]) -> str:
    """Cria um access token de curta duracao (padrao 30min)."""
    return criar_token(
        dados,
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def criar_refresh_token(dados: dict[str, Any]) -> str:
    """Cria um refresh token de longa duracao (padrao 7 dias).

    Novo no Projeto Financas — Gerezin nao tinha refresh token,
    o que fazia o usuario ter que relogar a cada 24h.
    """
    return criar_token(
        dados,
        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def verificar_token(token: str) -> dict:
    """Decodifica e valida um token JWT.

    Levanta HTTPException se o token for invalido ou expirado.
    Adaptado do Gerezin (get_current_user), mas sem a logica
    de buscar o perfil — isso vem do banco na Fase 3.
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expirado. Utilize o refresh token para renovar.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido.",
        )


async def obter_usuario_atual(token: str = Depends(oauth2_scheme)) -> dict:
    """Dependency do FastAPI — identifica o usuario a partir do access token.

    Retorna `user_id` e `tenant_id` (ambos UUID em string). A validacao de que
    o usuario ainda existe/esta ativo acontece na dependency de banco
    (`get_db_com_tenant`), que ja tem o tenant setado e usa o proprio RLS para
    conferir a consistencia usuario<->tenant.

    Recusa refresh tokens: so `type == "access"` autentica requests.
    """
    payload = verificar_token(token)
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de acesso invalido.",
        )
    user_id = payload.get("sub")
    tenant_id = payload.get("tenant_id")
    if not user_id or not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido — sem identificacao de usuario.",
        )
    return {"user_id": user_id, "tenant_id": tenant_id}
