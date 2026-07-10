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

from sqlalchemy import text


async def aplicar_tenant(conn, tenant_id: UUID | str) -> None:
    """Seta `app.current_tenant` no escopo da transação corrente (SET LOCAL).

    `conn` pode ser uma AsyncConnection ou AsyncSession — ambas expõem
    `execute`. Deve ser chamada dentro de uma transação já aberta.
    """
    await conn.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(tenant_id)},
    )
