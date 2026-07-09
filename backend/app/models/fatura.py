"""
fatura.py — Fatura do cartão de crédito (o ciclo/período).

O valor da fatura é derivado (Σ transações do cartão no ciclo).
transacao_pagamento_id aponta p/ a perna da transferência que pagou a fatura;
a FK é adicionada na migration (dependência circular com `transacoes`).
"""

import uuid
from datetime import date

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Fatura(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "faturas"
    __table_args__ = (
        UniqueConstraint("conta_id", "ano", "mes", name="uq_faturas_ciclo"),
        CheckConstraint(
            "status IN ('aberta', 'fechada', 'paga')", name="ck_faturas_status"
        ),
        CheckConstraint("mes BETWEEN 1 AND 12", name="ck_faturas_mes"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conta_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contas.id", ondelete="CASCADE"),
        nullable=False,
    )
    ano: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    mes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    data_fechamento: Mapped[date] = mapped_column(Date, nullable=False)
    data_vencimento: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="aberta"
    )
    # FK p/ transacoes adicionada manualmente na migration (ciclo de dependência).
    transacao_pagamento_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
