"""contas.py — GET /api/v1/contas (com saldo derivado)."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import ContaResponse

router = APIRouter()


@router.get("", response_model=list[ContaResponse])
async def listar_contas(db: AsyncSession = Depends(get_db_com_tenant)):
    """Contas do tenant com o saldo atual derivado (nunca armazenado):
    saldo_inicial + Σ(entrada - saida). O RLS filtra contas e transações pelo
    tenant, então o LEFT JOIN só soma as movimentações do próprio tenant."""
    res = await db.execute(
        text(
            "SELECT c.id, c.nome, c.tipo, c.ativo, c.limite, "
            "       c.dia_fechamento, c.dia_vencimento, "
            "       c.saldo_inicial + COALESCE(SUM("
            "           CASE WHEN t.sentido = 'entrada' THEN t.valor "
            "                ELSE -t.valor END), 0) AS saldo "
            "FROM contas c "
            "LEFT JOIN transacoes t ON t.conta_id = c.id "
            "GROUP BY c.id "
            "ORDER BY c.nome"
        )
    )
    return res.fetchall()
