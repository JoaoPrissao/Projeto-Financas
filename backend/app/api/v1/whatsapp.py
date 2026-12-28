"""whatsapp.py — Rotas do bot (/api/v1/whatsapp).

parear/canal são autenticadas (JWT + RLS). simulacao é o canal de
desenvolvimento: pré-tenant, bloqueada em produção (404) e
protegida por segredo compartilhado.
"""

import secrets
from typing import Callable

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_session_factory
from app.core.deps import get_db_com_tenant
from app.schemas.whatsapp import (
    CanalStatus,
    PareamentoRequest,
    PareamentoResponse,
    SimulacaoRequest,
    SimulacaoResponse,
)
from app.services.whatsapp_extrator import Extrator, get_criar_extrator
from app.services.whatsapp_service import processar_com_sessoes

router = APIRouter()

_TENANT_EXPR = "NULLIF(current_setting('app.current_tenant', true), '')::uuid"


@router.post(
    "/parear",
    response_model=PareamentoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def parear(
    payload: PareamentoRequest,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Gera um código de 6 dígitos (validade 10 min) para vincular um telefone.

    A conta é validada sob RLS: um id de outra tenant não é encontrado -> 404,
    nunca alcança o INSERT do código."""
    conta = (
        await db.execute(
            text("SELECT id FROM contas WHERE id = :id"),
            {"id": payload.conta_padrao_id},
        )
    ).scalar()
    if conta is None:
        raise HTTPException(status_code=404, detail="Conta não encontrada.")

    codigo = f"{secrets.randbelow(1_000_000):06d}"
    row = (
        await db.execute(
            text(
                "INSERT INTO codigos_pareamento "
                "(tenant_id, usuario_id, conta_padrao_id, codigo, expira_em) "
                "VALUES ("
                f"  {_TENANT_EXPR}, "
                "  (SELECT id FROM usuarios WHERE tenant_id = "
                f"     {_TENANT_EXPR} ORDER BY created_at LIMIT 1), "
                "  :conta, :codigo, now() + interval '10 minutes'"
                ") RETURNING expira_em"
            ),
            {"conta": payload.conta_padrao_id, "codigo": codigo},
        )
    ).fetchone()
    return {"codigo": codigo, "expira_em": row.expira_em}


@router.get("/canal", response_model=CanalStatus)
async def status_canal(db: AsyncSession = Depends(get_db_com_tenant)):
    """Status do vínculo do tenant (o mais recente, se houver mais de um)."""
    row = (
        await db.execute(
            text(
                "SELECT telefone, conta_padrao_id, ativo FROM canais_whatsapp "
                "ORDER BY created_at DESC LIMIT 1"
            )
        )
    ).fetchone()
    if row is None:
        return {"conectado": False}
    return {
        "conectado": True,
        "telefone": row.telefone,
        "conta_padrao_id": row.conta_padrao_id,
        "ativo": row.ativo,
    }


@router.delete("/canal", status_code=status.HTTP_204_NO_CONTENT)
async def desparear(db: AsyncSession = Depends(get_db_com_tenant)):
    """Remove o(s) vínculo(s) do tenant. Idempotente (sem vínculo -> 204)."""
    telefones = (await db.scalars(text(
        "SELECT telefone FROM canais_whatsapp ORDER BY telefone"
    ))).all()
    for telefone in telefones:
        await db.execute(
            text("SELECT public.whatsapp_travar_telefone(:telefone)"), {"telefone": telefone},
        )
    if telefones:
        await db.execute(
            text("DELETE FROM canais_whatsapp WHERE telefone = ANY(:telefones)"),
            {"telefones": telefones},
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/simulacao", response_model=SimulacaoResponse)
async def simulacao(
    payload: SimulacaoRequest,
    x_simulacao_secret: str | None = Header(default=None),
    fabrica=Depends(get_session_factory),
    criar_extrator: Callable[[], Extrator] = Depends(get_criar_extrator),
):
    """Canal simulado (dev-only). Faz o papel do WhatsApp: recebe (telefone,
    texto) e devolve o que o bot responderia. Bloqueado em produção (404) e
    protegido por segredo compartilhado."""
    if settings.AMBIENTE == "prod":
        raise HTTPException(status_code=404, detail="Not Found")
    if (
        not settings.WHATSAPP_SIMULACAO_SECRET
        or x_simulacao_secret != settings.WHATSAPP_SIMULACAO_SECRET
    ):
        raise HTTPException(status_code=401, detail="Segredo inválido.")

    resposta = await processar_com_sessoes(
        fabrica, criar_extrator, payload.telefone, payload.texto
    )
    return {"resposta": resposta}
