"""categorias.py — GET /api/v1/categorias (globais do sistema + do tenant)."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import CategoriaResponse

router = APIRouter()


@router.get("", response_model=list[CategoriaResponse])
async def listar_categorias(db: AsyncSession = Depends(get_db_com_tenant)):
    """As categorias globais (tenant_id NULL) e as do próprio tenant. O RLS
    (policy categorias_leitura) já garante que só essas duas fatias aparecem."""
    res = await db.execute(
        text(
            "SELECT id, nome, tipo, cor, icone, (tenant_id IS NULL) AS is_global "
            "FROM categorias ORDER BY tipo, nome"
        )
    )
    return res.fetchall()
