"""
orcamento.py — Teto de gasto por categoria por mês.

O realizado (quanto já foi gasto) é derivado das transações filtradas por
categoria + período. Um orçamento por (tenant, categoria, ano, mes).
"""

import uuid
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Numeric,
    SmallInteger,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Orcamento(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "orcamentos"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "categoria_id", "ano", "mes",
            name="uq_orcamentos_categoria_periodo",
        ),
        CheckConstraint("mes BETWEEN 1 AND 12", name="ck_orcamentos_mes"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    categoria_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categorias.id", ondelete="CASCADE"),
        nullable=False,
    )
    ano: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    mes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    valor_limite: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
