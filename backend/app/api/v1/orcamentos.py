"""orcamentos.py — GET /api/v1/orcamentos (teto de gasto por categoria)."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import OrcamentoResponse

router = APIRouter()


def _status(percentual: float) -> str:
    if percentual > 100:
        return "estourado"
    if percentual >= 80:
        return "alerta"
    return "ok"


@router.get("", response_model=list[OrcamentoResponse])
async def listar_orcamentos(
    db: AsyncSession = Depends(get_db_com_tenant),
    ano: int = Query(default_factory=lambda: date.today().year),
    mes: int = Query(default_factory=lambda: date.today().month, ge=1, le=12),
):
    """Orçamentos do período (ano/mes, default mês corrente). Não existe campo
    `nome` próprio em orcamentos — `nome`/`categoria` carregam o nome da
    categoria vinculada. `usado` soma as despesas da categoria no mesmo
    período. `status`: ok (<80%), alerta (80-100%), estourado (>100%)."""
    res = await db.execute(
        text(
            "SELECT o.id, cat.nome AS categoria, o.valor_limite AS limite, "
            "       COALESCE(gastos.total, 0) AS usado "
            "FROM orcamentos o "
            "JOIN categorias cat ON cat.id = o.categoria_id "
            "LEFT JOIN ( "
            "    SELECT categoria_id, SUM(valor) AS total "
            "    FROM transacoes "
            "    WHERE tipo = 'despesa' "
            "      AND EXTRACT(YEAR FROM data) = :ano "
            "      AND EXTRACT(MONTH FROM data) = :mes "
            "    GROUP BY categoria_id "
            ") gastos ON gastos.categoria_id = o.categoria_id "
            "WHERE o.ano = :ano AND o.mes = :mes "
            "ORDER BY cat.nome"
        ),
        {"ano": ano, "mes": mes},
    )
    orcamentos = []
    for row in res.fetchall():
        limite = float(row.limite)
        usado = float(row.usado)
        percentual = (usado / limite * 100) if limite else 0.0
        orcamentos.append(
            {
                "id": row.id,
                "nome": row.categoria,
                "categoria": row.categoria,
                "limite": limite,
                "usado": usado,
                "disponivel": limite - usado,
                "percentual": percentual,
                "status": _status(percentual),
            }
        )
    return orcamentos
