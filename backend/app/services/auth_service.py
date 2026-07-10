"""
auth_service.py — Regras de negócio de autenticação.

Login e signup são pré-contexto de tenant: usam as funções SECURITY DEFINER
(`auth_buscar_usuario_por_email`, `auth_criar_tenant_e_usuario`) que bypassam o
RLS fail-closed. O email é normalizado (trim + lowercase) no signup e no login
para que a chave global de login seja consistente.
"""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    criar_access_token,
    criar_refresh_token,
    gerar_hash_senha,
    verificar_senha,
    verificar_token,
)


# Hash bcrypt descartável, computado uma vez no import. Usado quando o email não
# existe, para que o login gaste SEMPRE o tempo de um bcrypt — sem isso, a
# ausência do custo do hash vazaria por timing quais emails estão cadastrados
# (enumeração de usuários).
_SENHA_HASH_DUMMY = gerar_hash_senha("timing-attack-mitigation-dummy")


def _normaliza_email(email: str) -> str:
    return email.strip().lower()


def _emitir_tokens(user_id: uuid.UUID, tenant_id: uuid.UUID) -> dict:
    claims = {"sub": str(user_id), "tenant_id": str(tenant_id)}
    return {
        "access_token": criar_access_token({**claims, "type": "access"}),
        "refresh_token": criar_refresh_token({**claims, "type": "refresh"}),
        "token_type": "bearer",
    }


async def registrar(
    db: AsyncSession, email: str, senha: str, nome: str
) -> dict:
    """Cria tenant + usuário dono e devolve o par de tokens.

    Email duplicado (UNIQUE global) vira 409; o rollback da sessão desfaz o
    tenant recém-criado na mesma transação (sem tenant órfão)."""
    email = _normaliza_email(email)
    senha_hash = gerar_hash_senha(senha)
    try:
        res = await db.execute(
            text(
                "SELECT usuario_id, tenant_id "
                "FROM auth_criar_tenant_e_usuario(:e, :h, :n, :nt)"
            ),
            {"e": email, "h": senha_hash, "n": nome, "nt": nome},
        )
        row = res.fetchone()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="E-mail já cadastrado.",
        )
    return _emitir_tokens(row.usuario_id, row.tenant_id)


async def autenticar(db: AsyncSession, email: str, senha: str) -> dict:
    """Valida credenciais e devolve o par de tokens.

    Mensagem genérica (401) tanto para email inexistente quanto para senha
    errada — não revela se o email existe."""
    email = _normaliza_email(email)
    res = await db.execute(
        text(
            "SELECT id, tenant_id, senha_hash, ativo "
            "FROM auth_buscar_usuario_por_email(:e)"
        ),
        {"e": email},
    )
    row = res.fetchone()
    # Sempre roda o bcrypt (contra o hash real ou o dummy) para tempo constante.
    hash_para_verificar = row.senha_hash if row is not None else _SENHA_HASH_DUMMY
    senha_confere = verificar_senha(senha, hash_para_verificar)
    if row is None or not senha_confere:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas.",
        )
    if not row.ativo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário inativo.",
        )
    return _emitir_tokens(row.id, row.tenant_id)


def renovar(refresh_token: str) -> dict:
    """Emite um novo par de tokens a partir de um refresh token válido.

    MVP stateless: valida só assinatura + `type == "refresh"`. Não há
    revogação/blacklist (logout server-side fica para a Fase 6)."""
    payload = verificar_token(refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de refresh inválido.",
        )
    sub = payload.get("sub")
    tenant_id = payload.get("tenant_id")
    if not sub or not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido.",
        )
    return _emitir_tokens(sub, tenant_id)
