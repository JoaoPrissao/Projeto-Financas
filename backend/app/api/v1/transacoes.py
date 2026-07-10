"""transacoes.py — GET/POST /api/v1/transacoes."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import TransacaoCreate, TransacaoResponse

router = APIRouter()

_SENTIDO_POR_TIPO = {"despesa": "saida", "receita": "entrada"}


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


@router.post("", response_model=TransacaoResponse, status_code=status.HTTP_201_CREATED)
async def criar_transacao(
    payload: TransacaoCreate,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Cria uma transação (despesa/receita). `conta`/`categoria` chegam como
    nome; são resolvidos para id via SELECT sob RLS — só enxergam contas do
    próprio tenant e categorias globais + do tenant, então um nome de outro
    tenant nunca é encontrado (404), nunca alcança o INSERT. `sentido` é
    sempre derivado de `tipo`, o cliente não escolhe."""
    conta_id = (
        await db.execute(
            text("SELECT id FROM contas WHERE nome = :nome"),
            {"nome": payload.conta},
        )
    ).scalar()
    if conta_id is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")

    categoria_id = None
    if payload.categoria is not None:
        categoria_id = (
            await db.execute(
                text(
                    "SELECT id FROM categorias WHERE nome = :nome AND tipo = :tipo "
                    "ORDER BY tenant_id NULLS LAST LIMIT 1"
                ),
                {"nome": payload.categoria, "tipo": payload.tipo},
            )
        ).scalar()
        if categoria_id is None:
            raise HTTPException(status_code=404, detail="Categoria não encontrada.")

    row = (
        await db.execute(
            text(
                "INSERT INTO transacoes "
                "(tenant_id, conta_id, categoria_id, tipo, sentido, valor, "
                " data, descricao) "
                "VALUES ("
                "  NULLIF(current_setting('app.current_tenant', true), '')::uuid, "
                "  :conta_id, :categoria_id, :tipo, :sentido, :valor, "
                "  :data, :descricao"
                ") "
                "RETURNING id"
            ),
            {
                "conta_id": conta_id,
                "categoria_id": categoria_id,
                "tipo": payload.tipo,
                "sentido": _SENTIDO_POR_TIPO[payload.tipo],
                "valor": payload.valor,
                "data": payload.data,
                "descricao": payload.descricao,
            },
        )
    ).fetchone()

    return {
        "id": row.id,
        "tipo": payload.tipo,
        "descricao": payload.descricao,
        "valor": payload.valor,
        "categoria": payload.categoria,
        "conta": payload.conta,
        "data": payload.data,
        "categoria_id": categoria_id,
        "conta_id": conta_id,
    }
