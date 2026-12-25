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

from app.core import limitador
from app.core.deps import aplicar_tenant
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
        "refresh_token": criar_refresh_token(
            {**claims, "type": "refresh", "jti": str(uuid.uuid4())}
        ),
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
    errada — não revela se o email existe. Depois de LIMITE_LOGIN_FALHAS falhas
    no mesmo e-mail dentro da janela, responde 429 (SEG-01); só o 401 conta."""
    email = _normaliza_email(email)
    # Bloqueado responde antes do banco e do bcrypt. E-mail inexistente conta igual.
    if segundos := limitador.limitador_login.bloqueado(email):
        raise limitador.erro_429(segundos, limitador.MSG_LOGIN_BLOQUEADO)
    res = await db.execute(
        text(
            "SELECT id, tenant_id, senha_hash, ativo "
            "FROM auth_buscar_usuario_por_email(:e)"
        ),
        {"e": email},
    )
    row = res.fetchone()
    # Segunda checagem, depois do último await: pedidos simultâneos passam juntos
    # pela primeira, e sem esta o limite valeria só para os que chegam depois.
    # Daqui até o `registrar` não há await (o bcrypt é síncrono), então a
    # checagem e a contagem são atômicas no event loop.
    if segundos := limitador.limitador_login.bloqueado(email):
        raise limitador.erro_429(segundos, limitador.MSG_LOGIN_BLOQUEADO)
    # Sempre roda o bcrypt (contra o hash real ou o dummy) para tempo constante.
    hash_para_verificar = row.senha_hash if row is not None else _SENHA_HASH_DUMMY
    senha_confere = verificar_senha(senha, hash_para_verificar)
    if row is None or not senha_confere:
        limitador.limitador_login.registrar(email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas.",
        )
    if not row.ativo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário inativo.",
        )
    limitador.limitador_login.zerar(email)
    return _emitir_tokens(row.id, row.tenant_id)


def _jti_valido(payload: dict) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(payload.get("jti")))
    except ValueError:
        return None


async def renovar(db: AsyncSession, refresh_token: str) -> dict:
    """Emite um novo par de tokens a partir de um refresh token válido.

    Valida assinatura, `type == "refresh"` e que o `jti` não foi revogado pelo
    logout. Refresh sem `jti` (emitido antes da revogação existir) é recusado.
    Depois confere, sob o RLS do `tenant_id` do token, que o usuário existe e
    está ativo (mesmo padrão de `get_db_com_tenant`): inativo, inexistente ou de
    outro tenant é 401, para a sessão encerrar em vez de renovar sem fim.
    Não há rotação: o mesmo refresh renova até expirar ou ser revogado."""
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
    jti = _jti_valido(payload)
    revogado = True if jti is None else await db.scalar(
        text("SELECT auth_refresh_revogado(:j)"), {"j": jti}
    )
    if revogado:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de refresh inválido.",
        )
    # A política RLS compara `app.current_tenant` com uuid: texto que não é uuid
    # daria erro 500 no banco, então recusa antes.
    try:
        tenant_uuid = uuid.UUID(str(tenant_id))
        sub_uuid = uuid.UUID(str(sub))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido.",
        )
    await aplicar_tenant(db, tenant_uuid)
    ativo = await db.scalar(
        text("SELECT ativo FROM usuarios WHERE id = :id"), {"id": sub_uuid}
    )
    if not ativo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de refresh inválido.",
        )
    return _emitir_tokens(sub_uuid, tenant_uuid)


async def encerrar(db: AsyncSession, refresh_token: str) -> None:
    """Revoga o refresh token (logout). Nunca falha para o cliente.

    Só um refresh com assinatura válida, ainda não expirado e com `jti` grava
    linha; qualquer outra coisa é ignorada em silêncio, para que ninguém encha
    a lista de revogados com lixo."""
    try:
        payload = verificar_token(refresh_token)
    except HTTPException:
        return
    if payload.get("type") != "refresh":
        return
    jti = _jti_valido(payload)
    exp = payload.get("exp")
    if jti is None or exp is None:
        return
    await db.execute(
        text("SELECT auth_revogar_refresh(:j, to_timestamp(:e))"),
        {"j": jti, "e": float(exp)},
    )
