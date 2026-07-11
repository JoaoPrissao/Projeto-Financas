"""orcamentos.py — GET/POST /api/v1/orcamentos (teto de gasto por categoria)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import OrcamentoCreate, OrcamentoResponse

router = APIRouter()


def _status(percentual: float) -> str:
    if percentual > 100:
        return "estourado"
    if percentual >= 80:
        return "alerta"
    return "ok"


def _monta_resposta(id_, categoria: str, limite: float, usado: float) -> dict:
    percentual = (usado / limite * 100) if limite else 0.0
    return {
        "id": id_,
        "nome": categoria,
        "categoria": categoria,
        "limite": limite,
        "usado": usado,
        "disponivel": limite - usado,
        "percentual": percentual,
        "status": _status(percentual),
    }


async def _soma_gasto(db: AsyncSession, categoria_id, ano: int, mes: int) -> float:
    total = (
        await db.execute(
            text(
                "SELECT COALESCE(SUM(valor), 0) FROM transacoes "
                "WHERE categoria_id = :cat AND tipo = 'despesa' "
                "  AND EXTRACT(YEAR FROM data) = :ano "
                "  AND EXTRACT(MONTH FROM data) = :mes"
            ),
            {"cat": categoria_id, "ano": ano, "mes": mes},
        )
    ).scalar()
    return float(total)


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
    return [
        _monta_resposta(row.id, row.categoria, float(row.limite), float(row.usado))
        for row in res.fetchall()
    ]


@router.post("", response_model=OrcamentoResponse, status_code=status.HTTP_201_CREATED)
async def criar_orcamento(
    payload: OrcamentoCreate,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Cria um orçamento (teto de gasto) para uma categoria de despesa num
    período. `categoria` vem por nome, resolvida sob RLS — mesmo padrão de
    `POST /transacoes`. `usado` já reflete despesas existentes no período no
    momento da criação (não começa sempre zerado)."""
    categoria_id = (
        await db.execute(
            text(
                "SELECT id FROM categorias WHERE nome = :nome AND tipo = 'despesa' "
                "ORDER BY tenant_id NULLS LAST LIMIT 1"
            ),
            {"nome": payload.categoria},
        )
    ).scalar()
    if categoria_id is None:
        raise HTTPException(status_code=404, detail="Categoria não encontrada.")

    try:
        orcamento_id = (
            await db.execute(
                text(
                    "INSERT INTO orcamentos "
                    "(tenant_id, categoria_id, ano, mes, valor_limite) "
                    "VALUES ("
                    "  NULLIF(current_setting('app.current_tenant', true), '')::uuid, "
                    "  :categoria_id, :ano, :mes, :limite"
                    ") "
                    "RETURNING id"
                ),
                {
                    "categoria_id": categoria_id,
                    "ano": payload.ano,
                    "mes": payload.mes,
                    "limite": payload.limite,
                },
            )
        ).scalar()
    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Já existe um orçamento para essa categoria nesse período.",
        )

    usado = await _soma_gasto(db, categoria_id, payload.ano, payload.mes)
    return _monta_resposta(orcamento_id, payload.categoria, payload.limite, usado)
