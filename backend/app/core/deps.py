"""
deps.py — Dependencies de acesso a dados com contexto de tenant (RLS).

O role da aplicação (`financas_app`) roda sob RLS fail-closed: sem o GUC
`app.current_tenant` setado, nenhuma linha das tabelas de negócio é visível.
Toda request autenticada precisa setar esse GUC ANTES de qualquer query.

`aplicar_tenant` usa `set_config(..., is_local => true)` — equivalente a
`SET LOCAL`: o valor vale só até o fim da transação corrente e é revertido
automaticamente. Isso é obrigatório com pool de conexões: `SET` (session-scoped)
vazaria o tenant para a próxima request que reaproveitasse a mesma conexão
física — um vazamento cross-tenant. O valor é passado como bind param (nunca
interpolado) para evitar qualquer injeção via tenant_id.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import obter_usuario_atual


async def aplicar_tenant(conn, tenant_id: UUID | str) -> None:
    """Seta `app.current_tenant` no escopo da transação corrente (SET LOCAL).

    `conn` pode ser uma AsyncConnection ou AsyncSession — ambas expõem
    `execute`. Deve ser chamada dentro de uma transação já aberta.
    """
    await conn.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(tenant_id)},
    )


async def get_db_com_tenant(
    usuario: dict = Depends(obter_usuario_atual),
    db: AsyncSession = Depends(get_db),
):
    """Sessão de banco pronta para queries de negócio: com o tenant do usuário
    autenticado já aplicado (SET LOCAL) e o usuário validado.

    A validação é feita SOB o RLS já setado — se o token carregasse um
    `tenant_id` inconsistente com o `user_id`, o SELECT não acharia o usuário
    (o próprio RLS reprova a combinação) e a request cai em 401. Defesa em
    profundidade sobre a assinatura do JWT.
    """
    await aplicar_tenant(db, usuario["tenant_id"])
    res = await db.execute(
        text("SELECT ativo FROM usuarios WHERE id = :id"),
        {"id": usuario["user_id"]},
    )
    row = res.fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário não encontrado.",
        )
    if not row.ativo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usuário inativo.",
        )
    yield db
