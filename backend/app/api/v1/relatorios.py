"""relatorios.py — GET /api/v1/relatorios (total por categoria/tipo no período).

Formato ainda não fechado com o João (ver Obsidian: decisão registrada em
"Regras de Negócio.md" para revisão futura) — proposta razoável para o MVP:
agrupa despesas e receitas do período (ano/mes, default mês corrente) por
categoria, sempre excluindo transferência.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import RelatorioCategoriaResponse

router = APIRouter()


@router.get("", response_model=list[RelatorioCategoriaResponse])
async def listar_relatorios(
    db: AsyncSession = Depends(get_db_com_tenant),
    ano: int = Query(default_factory=lambda: date.today().year),
    mes: int = Query(default_factory=lambda: date.today().month, ge=1, le=12),
):
    """Total (soma de valor) e quantidade de transações por categoria+tipo no
    período. `categoria=null` agrupa transações sem categoria vinculada.
    Exclui sempre tipo='transferencia'."""
    res = await db.execute(
        text(
            "SELECT cat.nome AS categoria, t.tipo AS tipo, "
            "       SUM(t.valor) AS total, COUNT(*) AS quantidade "
            "FROM transacoes t "
            "LEFT JOIN categorias cat ON cat.id = t.categoria_id "
            "WHERE t.tipo != 'transferencia' "
            "  AND EXTRACT(YEAR FROM t.data) = :ano "
            "  AND EXTRACT(MONTH FROM t.data) = :mes "
            "GROUP BY cat.nome, t.tipo "
            "ORDER BY t.tipo, total DESC"
        ),
        {"ano": ano, "mes": mes},
    )
    return [
        {
            "categoria": row.categoria,
            "tipo": row.tipo,
            "total": float(row.total),
            "quantidade": row.quantidade,
        }
        for row in res.fetchall()
    ]
