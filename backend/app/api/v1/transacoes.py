"""transacoes.py — GET/POST/PUT/DELETE /api/v1/transacoes."""

from datetime import date
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import (
    TransacaoCreate,
    TransacaoResponse,
    TransferenciaCreate,
)

router = APIRouter()

_SENTIDO_POR_TIPO = {"despesa": "saida", "receita": "entrada"}


async def _resolve_conta(db: AsyncSession, nome: str) -> UUID:
    conta_id = (
        await db.execute(
            text("SELECT id FROM contas WHERE nome = :nome"), {"nome": nome}
        )
    ).scalar()
    if conta_id is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")
    return conta_id


async def _resolve_categoria(
    db: AsyncSession, nome: str | None, tipo: str
) -> UUID | None:
    if nome is None:
        return None
    categoria_id = (
        await db.execute(
            text(
                "SELECT id FROM categorias WHERE nome = :nome AND tipo = :tipo "
                "ORDER BY tenant_id NULLS LAST LIMIT 1"
            ),
            {"nome": nome, "tipo": tipo},
        )
    ).scalar()
    if categoria_id is None:
        raise HTTPException(status_code=404, detail="Categoria não encontrada.")
    return categoria_id


async def _resolve_tags(db: AsyncSession, nomes: list[str]) -> list[UUID]:
    """Get-or-create por nome (já normalizado lowercase pelo schema): tag
    existente do tenant é reaproveitada; nome novo cria a tag na hora. Nunca
    levanta 404 — diferente de conta/categoria, tag não precisa existir
    antes."""
    tag_ids = []
    for nome in nomes:
        tag_id = (
            await db.execute(
                text(
                    "INSERT INTO tags (tenant_id, nome) "
                    "VALUES ("
                    "  NULLIF(current_setting('app.current_tenant', true), '')::uuid, "
                    "  :nome"
                    ") "
                    "ON CONFLICT (tenant_id, nome) DO UPDATE SET nome = EXCLUDED.nome "
                    "RETURNING id"
                ),
                {"nome": nome},
            )
        ).scalar()
        tag_ids.append(tag_id)
    return tag_ids


async def _vincula_tags(
    db: AsyncSession, transacao_id: UUID, tag_ids: list[UUID]
) -> None:
    for tag_id in tag_ids:
        await db.execute(
            text(
                "INSERT INTO transacao_tags (transacao_id, tag_id, tenant_id) "
                "VALUES ("
                "  :transacao_id, :tag_id, "
                "  NULLIF(current_setting('app.current_tenant', true), '')::uuid"
                ")"
            ),
            {"transacao_id": transacao_id, "tag_id": tag_id},
        )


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
            "       t.conta_id, con.nome AS conta, "
            "       COALESCE(tg.nomes, ARRAY[]::text[]) AS tags "
            "FROM transacoes t "
            "LEFT JOIN categorias cat ON cat.id = t.categoria_id "
            "JOIN contas con ON con.id = t.conta_id "
            "LEFT JOIN ( "
            "    SELECT tt.transacao_id, "
            "           array_agg(tag.nome ORDER BY tag.nome) AS nomes "
            "    FROM transacao_tags tt "
            "    JOIN tags tag ON tag.id = tt.tag_id "
            "    GROUP BY tt.transacao_id "
            ") tg ON tg.transacao_id = t.id "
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
    conta_id = await _resolve_conta(db, payload.conta)
    categoria_id = await _resolve_categoria(db, payload.categoria, payload.tipo)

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

    tag_ids = await _resolve_tags(db, payload.tags)
    await _vincula_tags(db, row.id, tag_ids)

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
        "tags": sorted(payload.tags),
    }


@router.post(
    "/transferencia",
    response_model=list[TransacaoResponse],
    status_code=status.HTTP_201_CREATED,
)
async def criar_transferencia(
    payload: TransferenciaCreate,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Transferência entre 2 contas do próprio tenant: 2 linhas em
    `transacoes` com o mesmo `transferencia_id` (origem `saida`, destino
    `entrada`), sem categoria — mover dinheiro entre contas próprias não é
    receita nem despesa. `conta_origem`/`conta_destino` resolvidas por nome
    sob RLS, mesma defesa do POST normal."""
    conta_origem_id = await _resolve_conta(db, payload.conta_origem)
    conta_destino_id = await _resolve_conta(db, payload.conta_destino)
    transferencia_id = uuid4()

    res = await db.execute(
        text(
            "INSERT INTO transacoes "
            "(tenant_id, conta_id, tipo, sentido, valor, data, descricao, "
            " transferencia_id) "
            "VALUES "
            "  (NULLIF(current_setting('app.current_tenant', true), '')::uuid, "
            "   :conta_origem, 'transferencia', 'saida', :valor, :data, "
            "   :descricao, :transferencia_id), "
            "  (NULLIF(current_setting('app.current_tenant', true), '')::uuid, "
            "   :conta_destino, 'transferencia', 'entrada', :valor, :data, "
            "   :descricao, :transferencia_id) "
            "RETURNING id, sentido"
        ),
        {
            "conta_origem": conta_origem_id,
            "conta_destino": conta_destino_id,
            "valor": payload.valor,
            "data": payload.data,
            "descricao": payload.descricao,
            "transferencia_id": transferencia_id,
        },
    )
    por_sentido = {row.sentido: row.id for row in res.fetchall()}

    tag_ids = await _resolve_tags(db, payload.tags)
    await _vincula_tags(db, por_sentido["saida"], tag_ids)
    await _vincula_tags(db, por_sentido["entrada"], tag_ids)

    base = {
        "tipo": "transferencia",
        "descricao": payload.descricao,
        "valor": payload.valor,
        "categoria": None,
        "data": payload.data,
        "categoria_id": None,
        "tags": sorted(payload.tags),
    }
    return [
        {**base, "id": por_sentido["saida"], "conta": payload.conta_origem, "conta_id": conta_origem_id},
        {**base, "id": por_sentido["entrada"], "conta": payload.conta_destino, "conta_id": conta_destino_id},
    ]


@router.put("/{transacao_id}", response_model=TransacaoResponse)
async def atualizar_transacao(
    transacao_id: UUID,
    payload: TransacaoCreate,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Substitui uma transação existente. Mesma resolução de `conta`/`categoria`
    por nome do POST. O RLS (`USING`) só enxerga linhas do próprio tenant — um
    id de outro tenant não é encontrado pelo UPDATE, gerando 404 (nunca 403,
    para não confirmar a existência do recurso alheio)."""
    conta_id = await _resolve_conta(db, payload.conta)
    categoria_id = await _resolve_categoria(db, payload.categoria, payload.tipo)

    row = (
        await db.execute(
            text(
                "UPDATE transacoes SET "
                "  conta_id = :conta_id, categoria_id = :categoria_id, "
                "  tipo = :tipo, sentido = :sentido, valor = :valor, "
                "  data = :data, descricao = :descricao "
                "WHERE id = :id "
                "RETURNING id"
            ),
            {
                "id": transacao_id,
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
    if row is None:
        raise HTTPException(status_code=404, detail="Transação não encontrada.")

    await db.execute(
        text("DELETE FROM transacao_tags WHERE transacao_id = :id"),
        {"id": transacao_id},
    )
    tag_ids = await _resolve_tags(db, payload.tags)
    await _vincula_tags(db, transacao_id, tag_ids)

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
        "tags": sorted(payload.tags),
    }


@router.delete("/{transacao_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deletar_transacao(
    transacao_id: UUID,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Remove uma transação. Mesma defesa do PUT: o RLS restringe o DELETE ao
    próprio tenant, então um id de outro tenant vira 404, nunca um DELETE
    silencioso de 0 linhas disfarçado de sucesso."""
    row = (
        await db.execute(
            text("DELETE FROM transacoes WHERE id = :id RETURNING id"),
            {"id": transacao_id},
        )
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Transação não encontrada.")
