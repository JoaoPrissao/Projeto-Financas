"""tags.py — CRUD de /api/v1/tags."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import TagCreate, TagResponse, TagUpdate

router = APIRouter()


@router.get("", response_model=list[TagResponse])
async def listar_tags(db: AsyncSession = Depends(get_db_com_tenant)):
    """Tags do tenant, para autocomplete. O RLS garante isolamento por tenant."""
    res = await db.execute(text("SELECT id, nome FROM tags ORDER BY nome"))
    return res.fetchall()


@router.post("", response_model=TagResponse, status_code=status.HTTP_201_CREATED)
async def criar_tag(
    payload: TagCreate,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Cria uma tag explicitamente. `nome` já chega normalizado
    (trim+lowercase) pelo schema. Duplicata (mesmo nome no tenant) vira 409."""
    try:
        tag_id = (
            await db.execute(
                text(
                    "INSERT INTO tags (tenant_id, nome) "
                    "VALUES ("
                    "  NULLIF(current_setting('app.current_tenant', true), '')::uuid, "
                    "  :nome"
                    ") "
                    "RETURNING id"
                ),
                {"nome": payload.nome},
            )
        ).scalar()
    except IntegrityError:
        raise HTTPException(
            status_code=409, detail="Já existe uma tag com esse nome."
        )

    return {"id": tag_id, "nome": payload.nome}


@router.put("/{tag_id}", response_model=TagResponse)
async def atualizar_tag(
    tag_id: UUID,
    payload: TagUpdate,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Renomeia uma tag. RLS (`UPDATE ... WHERE id`) restringe ao próprio
    tenant — id de outro tenant vira 404, nunca 403 (mesmo padrão de
    PUT /transacoes/{id})."""
    try:
        row = (
            await db.execute(
                text("UPDATE tags SET nome = :nome WHERE id = :id RETURNING id"),
                {"id": tag_id, "nome": payload.nome},
            )
        ).fetchone()
    except IntegrityError:
        raise HTTPException(
            status_code=409, detail="Já existe uma tag com esse nome."
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Tag não encontrada.")

    return {"id": row.id, "nome": payload.nome}


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deletar_tag(
    tag_id: UUID,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Apaga a tag. ON DELETE CASCADE em transacao_tags desvincula de todas
    as transações sem apagá-las. Mesma defesa RLS do DELETE /transacoes/{id}."""
    row = (
        await db.execute(
            text("DELETE FROM tags WHERE id = :id RETURNING id"), {"id": tag_id}
        )
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Tag não encontrada.")
