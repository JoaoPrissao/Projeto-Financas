"""canal_whatsapp.py — Vínculo telefone↔tenant do bot de WhatsApp.

telefone é UNIQUE global (a resolução inbound acha o tenant só pelo número).
"""

import uuid

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class CanalWhatsapp(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "canais_whatsapp"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    telefone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    conta_padrao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contas.id", ondelete="CASCADE"),
        nullable=False,
    )
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
