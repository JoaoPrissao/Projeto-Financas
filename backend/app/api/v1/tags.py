"""tags.py — CRUD de /api/v1/tags."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import TagCreate, TagResponse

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
