"""
tag.py — Tag de transação, livre e reaproveitável dentro do tenant.

Nome normalizado (trim + lowercase) na camada de schema Pydantic antes de
gravar/comparar — UNIQUE(tenant_id, nome) garante a regra mesmo sob
concorrência (ver app/schemas/financeiro.py: _normaliza_nome_tag).
"""

import uuid

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Tag(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("tenant_id", "nome", name="uq_tags_tenant_nome"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    nome: Mapped[str] = mapped_column(String(40), nullable=False)
