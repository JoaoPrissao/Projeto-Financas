"""contas.py — GET/POST /api/v1/contas (com saldo derivado)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db_com_tenant
from app.schemas.financeiro import ContaCreate, ContaResponse

router = APIRouter()


@router.get("", response_model=list[ContaResponse])
async def listar_contas(db: AsyncSession = Depends(get_db_com_tenant)):
    """Contas do tenant com o saldo atual derivado (nunca armazenado):
    saldo_inicial + Σ(entrada - saida). O RLS filtra contas e transações pelo
    tenant, então o LEFT JOIN só soma as movimentações do próprio tenant."""
    res = await db.execute(
        text(
            "SELECT c.id, c.nome, c.tipo, c.ativo, c.limite, "
            "       c.dia_fechamento, c.dia_vencimento, "
            "       c.saldo_inicial + COALESCE(SUM("
            "           CASE WHEN t.sentido = 'entrada' THEN t.valor "
            "                ELSE -t.valor END), 0) AS saldo "
            "FROM contas c "
            "LEFT JOIN transacoes t ON t.conta_id = c.id "
            "GROUP BY c.id "
            "ORDER BY c.nome"
        )
    )
    return res.fetchall()


@router.post("", response_model=ContaResponse, status_code=status.HTTP_201_CREATED)
async def criar_conta(
    payload: ContaCreate,
    db: AsyncSession = Depends(get_db_com_tenant),
):
    """Cria uma conta. Campos de cartão (`limite`, `dia_fechamento`,
    `dia_vencimento`) já vêm validados pelo schema conforme `tipo`. Conta
    nova não tem transações ainda, então `saldo == saldo_inicial`.

    O nome é único por tenant, sem diferenciar caixa nem espaços nas pontas
    (índice `uq_contas_tenant_nome`): homônima vira 409. Qualquer outra
    violação de integridade é relançada, para não mascarar bug como 409."""
    try:
        row = (
            await db.execute(
                text(
                    "INSERT INTO contas "
                    "(tenant_id, nome, tipo, saldo_inicial, limite, "
                    " dia_fechamento, dia_vencimento) "
                    "VALUES ("
                    "  NULLIF(current_setting('app.current_tenant', true), '')::uuid, "
                    "  :nome, :tipo, :saldo_inicial, :limite, "
                    "  :dia_fechamento, :dia_vencimento"
                    ") "
                    "RETURNING id, ativo"
                ),
                {
                    "nome": payload.nome,
                    "tipo": payload.tipo,
                    "saldo_inicial": payload.saldo_inicial,
                    "limite": payload.limite,
                    "dia_fechamento": payload.dia_fechamento,
                    "dia_vencimento": payload.dia_vencimento,
                },
            )
        ).fetchone()
    except IntegrityError as erro:
        if "uq_contas_tenant_nome" in str(erro.orig):
            raise HTTPException(
                status_code=409, detail="Já existe uma conta com esse nome."
            )
        raise

    return {
        "id": row.id,
        "nome": payload.nome,
        "tipo": payload.tipo,
        "saldo": payload.saldo_inicial,
        "limite": payload.limite,
        "dia_fechamento": payload.dia_fechamento,
        "dia_vencimento": payload.dia_vencimento,
        "ativo": row.ativo,
    }
