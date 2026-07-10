"""transacoes.py — GET /api/v1/transacoes (lista paginada com filtros)."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import TransacaoResponse

router = APIRouter()


@router.get("", response_model=list[TransacaoResponse])
async def listar_transacoes(
    db: AsyncSession = Depends(get_db_com_tenant),
    tipo: str | None = Query(None, description="despesa | receita | transferencia"),
    data_inicio: date | None = Query(None),
    data_fim: date | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Transações do tenant, mais recentes primeiro. `categoria`/`conta` vêm com
    o nome (para exibição); `categoria_id`/`conta_id` acompanham para edição. O
    RLS garante que só as transações do próprio tenant sejam retornadas."""
    filtros = []
    params: dict = {"limit": limit, "offset": offset}
    if tipo:
        filtros.append("t.tipo = :tipo")
        params["tipo"] = tipo
    if data_inicio:
        filtros.append("t.data >= :data_inicio")
        params["data_inicio"] = data_inicio
    if data_fim:
        filtros.append("t.data <= :data_fim")
        params["data_fim"] = data_fim
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""

    res = await db.execute(
        text(
            "SELECT t.id, t.tipo, t.descricao, t.valor, t.data, "
            "       t.categoria_id, cat.nome AS categoria, "
            "       t.conta_id, con.nome AS conta "
            "FROM transacoes t "
            "LEFT JOIN categorias cat ON cat.id = t.categoria_id "
            "JOIN contas con ON con.id = t.conta_id "
            f"{where} "
            "ORDER BY t.data DESC, t.created_at DESC "
            "LIMIT :limit OFFSET :offset"
        ),
        params,
    )
    return res.fetchall()
