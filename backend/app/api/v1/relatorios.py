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
    InsightResponse,
    RelatorioCategoriaResponse,
)

router = APIRouter()

_MESES_PT = [
    "", "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
]


def _fmt_moeda(valor: float) -> str:
    return "R$ " + f"{abs(valor):,.0f}".replace(",", ".")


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


@router.get("/insights", response_model=list[InsightResponse])
async def insights_mensais(db: AsyncSession = Depends(get_db_com_tenant)):
    """Leituras do mês corrente (texto pronto). Cada leitura só entra quando
    se aplica; mês sem transações retorna []."""
    hoje = date.today()
    params = {"ano": hoje.year, "mes": hoje.month}
    mes_nome = _MESES_PT[hoje.month].capitalize()
    mes_ant_nome = _MESES_PT[12 if hoje.month == 1 else hoje.month - 1]

    base = (
        await db.execute(
            text(
                "SELECT COALESCE(SUM(valor) FILTER (WHERE tipo='receita'),0) AS receitas, "
                "       COALESCE(SUM(valor) FILTER (WHERE tipo='despesa'),0) AS despesas, "
                "       COUNT(*) FILTER (WHERE tipo IN ('receita','despesa')) AS qtd "
                "FROM transacoes "
                "WHERE EXTRACT(YEAR FROM data)=:ano AND EXTRACT(MONTH FROM data)=:mes"
            ),
            params,
        )
    ).one()
    receitas, despesas, qtd = float(base.receitas), float(base.despesas), base.qtd

    if qtd == 0:
        return []

    insights: list[dict] = []

    # 1. resultado do mês
    resultado = receitas - despesas
    if resultado > 0:
        insights.append({
            "titulo": "Resultado positivo",
            "descricao": f"{mes_nome} fecha com sobra de {_fmt_moeda(resultado)}.",
            "tom": "positivo",
        })
    elif resultado < 0:
        insights.append({
            "titulo": "Resultado negativo",
            "descricao": f"{mes_nome} fecha com déficit de {_fmt_moeda(resultado)}.",
            "tom": "negativo",
        })
    else:
        insights.append({
            "titulo": "Contas equilibradas",
            "descricao": f"{mes_nome} fecha empatado entre receitas e despesas.",
            "tom": "ambar",
        })

    # 2. comparação com mês anterior (só se há despesas nos dois)
    despesas_ant = float(
        (
            await db.execute(
                text(
                    "SELECT COALESCE(SUM(valor),0) FROM transacoes "
                    "WHERE tipo='despesa' AND date_trunc('month', data) "
                    "      = date_trunc('month', CURRENT_DATE) - interval '1 month'"
                )
            )
        ).scalar()
    )
    if despesas > 0 and despesas_ant > 0:
        variacao = round((despesas - despesas_ant) / despesas_ant * 100)
        if variacao > 0:
            insights.append({
                "titulo": "Despesas em alta",
                "descricao": f"Suas despesas ficaram {variacao}% acima de {mes_ant_nome}.",
                "tom": "ambar",
            })
        elif variacao < 0:
            insights.append({
                "titulo": "Despesas em queda",
                "descricao": f"Suas despesas ficaram {abs(variacao)}% abaixo de {mes_ant_nome}.",
                "tom": "positivo",
            })

    # 3. categoria dominante
    if despesas > 0:
        top = (
            await db.execute(
                text(
                    "SELECT cat.nome AS categoria, SUM(t.valor) AS total "
                    "FROM transacoes t LEFT JOIN categorias cat ON cat.id=t.categoria_id "
                    "WHERE t.tipo='despesa' AND EXTRACT(YEAR FROM t.data)=:ano "
                    "  AND EXTRACT(MONTH FROM t.data)=:mes "
                    "GROUP BY cat.nome ORDER BY total DESC LIMIT 1"
                ),
                params,
            )
        ).one()
        pct = round(float(top.total) / despesas * 100)
        nome_cat = top.categoria or "Sem categoria"
        insights.append({
            "titulo": f"{nome_cat} lidera os gastos",
            "descricao": f"{nome_cat} concentrou {pct}% das suas despesas.",
            "tom": "ambar",
        })

    # 4. pior orçamento do mês
    orc = (
        await db.execute(
            text(
                "SELECT cat.nome AS categoria, o.valor_limite AS limite, "
                "       COALESCE(g.total,0) AS usado "
                "FROM orcamentos o JOIN categorias cat ON cat.id=o.categoria_id "
                "LEFT JOIN (SELECT categoria_id, SUM(valor) AS total FROM transacoes "
                "           WHERE tipo='despesa' AND EXTRACT(YEAR FROM data)=:ano "
                "             AND EXTRACT(MONTH FROM data)=:mes GROUP BY categoria_id) g "
                "  ON g.categoria_id=o.categoria_id "
                "WHERE o.ano=:ano AND o.mes=:mes "
                "ORDER BY (COALESCE(g.total,0)/o.valor_limite) DESC LIMIT 1"
            ),
            params,
        )
    ).first()
    if orc is not None and orc.limite:
        pct = round(float(orc.usado) / float(orc.limite) * 100)
        if pct > 100:
            insights.append({
                "titulo": "Orçamento estourado",
                "descricao": f"Você estourou o orçamento de {orc.categoria} ({pct}%).",
                "tom": "negativo",
            })
        elif pct >= 80:
            insights.append({
                "titulo": "Orçamento no limite",
                "descricao": f"Você está em {pct}% do orçamento de {orc.categoria}.",
                "tom": "ambar",
            })

    return insights
