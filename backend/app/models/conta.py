"""
conta.py — Conta financeira (origem/destino do dinheiro).

tipo: corrente, poupanca, carteira ou cartao_credito.
Cartão de crédito tem limite + dia de fechamento + dia de vencimento
(obrigatórios só p/ cartão; nulos nos demais — garantido por CHECK).
Saldo atual NÃO é guardado: é derivado (saldo_inicial + Σ transações).
"""

import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Conta(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "contas"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('corrente', 'poupanca', 'carteira', 'cartao_credito')",
            name="ck_contas_tipo",
        ),
        # Campos de cartão obrigatórios sse tipo = cartao_credito; nulos senão.
        CheckConstraint(
            "(tipo = 'cartao_credito' AND limite IS NOT NULL "
            " AND dia_fechamento IS NOT NULL AND dia_vencimento IS NOT NULL) "
            "OR (tipo <> 'cartao_credito' AND limite IS NULL "
            " AND dia_fechamento IS NULL AND dia_vencimento IS NULL)",
            name="ck_contas_campos_cartao",
        ),
        CheckConstraint(
            "dia_fechamento IS NULL OR dia_fechamento BETWEEN 1 AND 28",
            name="ck_contas_dia_fechamento",
        ),
        CheckConstraint(
            "dia_vencimento IS NULL OR dia_vencimento BETWEEN 1 AND 28",
            name="ck_contas_dia_vencimento",
        ),
        # Nome único por tenant, sem diferenciar caixa nem espaços nas pontas.
        Index(
            "uq_contas_tenant_nome",
            "tenant_id",
            text("lower(btrim(nome))"),
            unique=True,
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    nome: Mapped[str] = mapped_column(String(120), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    saldo_inicial: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, server_default=text("0")
    )
    limite: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    dia_fechamento: Mapped[int | None] = mapped_column(
        SmallInteger, nullable=True
    )
    dia_vencimento: Mapped[int | None] = mapped_column(
        SmallInteger, nullable=True
    )
    ativo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
