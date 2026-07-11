"""
transacao.py — Núcleo do sistema. Cada linha afeta UMA conta.

tipo: classificação (despesa/receita/transferencia) — p/ relatórios.
sentido: direção no saldo (entrada/saida) — p/ a matemática.
  saldo = saldo_inicial + Σ(CASE WHEN sentido='entrada' THEN valor ELSE -valor END)
Transferência = 2 linhas com o mesmo transferencia_id (origem saida, destino entrada).
valor é sempre positivo (o sinal vem do sentido).
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Transacao(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "transacoes"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('despesa', 'receita', 'transferencia')",
            name="ck_transacoes_tipo",
        ),
        CheckConstraint(
            "sentido IN ('entrada', 'saida')", name="ck_transacoes_sentido"
        ),
        CheckConstraint("valor > 0", name="ck_transacoes_valor_positivo"),
        CheckConstraint(
            "(tipo = 'despesa' AND sentido = 'saida') "
            "OR (tipo = 'receita' AND sentido = 'entrada') "
            "OR (tipo = 'transferencia')",
            name="ck_transacoes_tipo_sentido",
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
        nullable=False, index=True,
    )
    categoria_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categorias.id", ondelete="SET NULL"),
        nullable=True,
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    sentido: Mapped[str] = mapped_column(String(10), nullable=False)
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    data: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    descricao: Mapped[str] = mapped_column(String(200), nullable=False)
    transferencia_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    fatura_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturas.id", ondelete="SET NULL"),
        nullable=True,
    )
    parcelamento_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("parcelamentos.id", ondelete="SET NULL"),
        nullable=True,
    )
    parcela_numero: Mapped[int | None] = mapped_column(
        SmallInteger, nullable=True
    )
    parcela_total: Mapped[int | None] = mapped_column(
        SmallInteger, nullable=True
    )
    recorrencia_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recorrencias.id", ondelete="SET NULL"),
        nullable=True,
    )
