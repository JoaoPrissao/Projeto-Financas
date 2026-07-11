"""
recorrencia.py — Molde de transação repetida (salário, aluguel, assinatura).

A engine que gera as transações a partir do molde é da Fase 3.
frequencia começa só com 'mensal' (enum preparado p/ semanal/anual).
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Recorrencia(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "recorrencias"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('despesa', 'receita')", name="ck_recorrencias_tipo"
        ),
        CheckConstraint(
            "frequencia IN ('mensal')", name="ck_recorrencias_frequencia"
        ),
        CheckConstraint(
            "dia_do_mes BETWEEN 1 AND 28", name="ck_recorrencias_dia"
        ),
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
    categoria_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categorias.id", ondelete="SET NULL"),
        nullable=True,
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    descricao: Mapped[str] = mapped_column(String(200), nullable=False)
    frequencia: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="mensal"
    )
    dia_do_mes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    data_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    data_fim: Mapped[date | None] = mapped_column(Date, nullable=True)
    ativa: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
