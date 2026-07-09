"""
parcelamento.py — Compra parcelada no cartão (o "cabeçalho").

As N parcelas são linhas em `transacoes` com parcelamento_id + parcela_numero.
A geração das parcelas é comportamento da Fase 3 (aqui só a tabela existe).
"""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Numeric, SmallInteger, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Parcelamento(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "parcelamentos"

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
    descricao: Mapped[str] = mapped_column(String(200), nullable=False)
    valor_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_parcelas: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    data_compra: Mapped[date] = mapped_column(Date, nullable=False)
