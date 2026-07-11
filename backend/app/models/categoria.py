"""
categoria.py — Classificação de transações.

tenant_id NULL = categoria global/padrão do sistema (visível a todos os
tenants, editável por nenhum). Estrutura plana com categoria_pai_id opcional
(subcategoria preparada). Cada categoria é de despesa OU receita.
"""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Categoria(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "categorias"
    __table_args__ = (
        CheckConstraint(
            "tipo IN ('despesa', 'receita')", name="ck_categorias_tipo"
        ),
    )

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    nome: Mapped[str] = mapped_column(String(80), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    categoria_pai_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("categorias.id", ondelete="SET NULL"),
        nullable=True,
    )
    cor: Mapped[str | None] = mapped_column(String(20), nullable=True)
    icone: Mapped[str | None] = mapped_column(String(60), nullable=True)
