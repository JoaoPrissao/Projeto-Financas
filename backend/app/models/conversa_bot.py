"""conversa_bot.py — Estado da máquina de confirmação, por telefone.

Um registro por telefone. estado alterna entre sem_pendencia e
aguardando_confirmacao; intencao guarda a transação pendente (JSONB).
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class ConversaBot(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "conversas_bot"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('sem_pendencia', 'aguardando_confirmacao')",
            name="ck_conversas_bot_estado",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    telefone: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    estado: Mapped[str] = mapped_column(
        String(30), nullable=False, default="sem_pendencia"
    )
    intencao: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    expira_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
