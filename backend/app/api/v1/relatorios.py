"""relatorios.py — GET /api/v1/relatorios (total por categoria/tipo no período).

Formato ainda não fechado com o João (ver Obsidian: decisão registrada em
"Regras de Negócio.md" para revisão futura) — proposta razoável para o MVP:
agrupa despesas e receitas do período (ano/mes, default mês corrente) por
categoria, sempre excluindo transferência.
"""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import (
    EvolucaoMensalResponse,
    RelatorioCategoriaResponse,
)

router = APIRouter()


@router.get("", response_model=list[RelatorioCategoriaResponse])
async def listar_relatorios(
    db: AsyncSession = Depends(get_db_com_tenant),
    granularidade: Literal["mes", "trimestre", "ano"] = "mes",
    ano: int = Query(default_factory=lambda: date.today().year),
    mes: int = Query(default_factory=lambda: date.today().month, ge=1, le=12),
):
    """Total (soma de valor) e quantidade de transações por categoria+tipo no
    período. `granularidade`: mes (ano+mes), trimestre (o trimestre que contém
    `mes`), ano (ano inteiro). `categoria=null` agrupa transações sem categoria.
    Exclui sempre tipo='transferencia'."""
    filtros = {"ano": ano}
    if granularidade == "mes":
        periodo = (
            "EXTRACT(YEAR FROM t.data) = :ano AND EXTRACT(MONTH FROM t.data) = :mes"
        )
        filtros["mes"] = mes
    elif granularidade == "trimestre":
        periodo = (
            "EXTRACT(YEAR FROM t.data) = :ano "
            "AND EXTRACT(QUARTER FROM t.data) = :trimestre"
        )
        filtros["trimestre"] = (mes - 1) // 3 + 1
    else:  # ano
        periodo = "EXTRACT(YEAR FROM t.data) = :ano"

    res = await db.execute(
        text(
            "SELECT cat.nome AS categoria, cat.cor AS cor, t.tipo AS tipo, "
            "       SUM(t.valor) AS total, COUNT(*) AS quantidade "
            "FROM transacoes t "
            "LEFT JOIN categorias cat ON cat.id = t.categoria_id "
            "WHERE t.tipo != 'transferencia' "
            f"  AND {periodo} "
            "GROUP BY cat.nome, cat.cor, t.tipo "
            "ORDER BY t.tipo, total DESC"
        ),
        filtros,
    )
    return [
        {
            "categoria": row.categoria,
            "cor": row.cor,
            "tipo": row.tipo,
            "total": float(row.total),
            "quantidade": row.quantidade,
        }
        for row in res.fetchall()
    ]


@router.get("/evolucao", response_model=list[EvolucaoMensalResponse])
async def evolucao_mensal(db: AsyncSession = Depends(get_db_com_tenant)):
    """Série dos últimos 12 meses: receitas e despesas somadas por mês
    (exclui transferência). `generate_series` garante os 12 pontos mesmo em
    meses sem transação."""
    res = await db.execute(
        text(
            "SELECT EXTRACT(YEAR FROM m)::int AS ano, "
            "       EXTRACT(MONTH FROM m)::int AS mes, "
            "       COALESCE(SUM(t.valor) FILTER (WHERE t.tipo = 'receita'), 0) AS receitas, "
            "       COALESCE(SUM(t.valor) FILTER (WHERE t.tipo = 'despesa'), 0) AS despesas "
            "FROM generate_series("
            "       date_trunc('month', CURRENT_DATE) - interval '11 months', "
            "       date_trunc('month', CURRENT_DATE), "
            "       interval '1 month') AS m "
            "LEFT JOIN transacoes t "
            "  ON date_trunc('month', t.data) = m "
            "  AND t.tipo IN ('receita', 'despesa') "
            "GROUP BY m "
            "ORDER BY m"
        )
    )
    return [
        {
            "ano": row.ano,
            "mes": row.mes,
            "receitas": float(row.receitas),
            "despesas": float(row.despesas),
        }
        for row in res.fetchall()
    ]
