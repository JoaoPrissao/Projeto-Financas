"""dashboard.py — GET /api/v1/dashboard (resumo do mês corrente)."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import ResumoFinanceiroResponse

router = APIRouter()


@router.get("", response_model=ResumoFinanceiroResponse)
async def obter_dashboard(db: AsyncSession = Depends(get_db_com_tenant)):
    """Receitas, despesas, resultado e quantidade do mês corrente (data do
    servidor). Exclui sempre tipo='transferencia' — senão infla os dois lados
    da soma. O RLS garante que só as transações do próprio tenant entram."""
    res = await db.execute(
        text(
            "SELECT "
            "  COALESCE(SUM(valor) FILTER (WHERE tipo = 'receita'), 0) AS receitas, "
            "  COALESCE(SUM(valor) FILTER (WHERE tipo = 'despesa'), 0) AS despesas, "
            "  COUNT(*) AS quantidade "
            "FROM transacoes "
            "WHERE tipo != 'transferencia' "
            "  AND date_trunc('month', data) = date_trunc('month', CURRENT_DATE)"
        )
    )
    row = res.fetchone()
    receitas = float(row.receitas)
    despesas = float(row.despesas)
    return {
        "receitas": receitas,
        "despesas": despesas,
        "resultado": receitas - despesas,
        "quantidade": row.quantidade,
    }
