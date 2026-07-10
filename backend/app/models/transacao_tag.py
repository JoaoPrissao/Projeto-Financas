"""
transacao_tag.py — Junção N:N entre transações e tags.

Sem UUIDMixin/TimestampMixin: é uma tabela de junção pura, com PK composta
(transacao_id, tag_id). `tenant_id` está denormalizado aqui só para permitir
a mesma policy RLS tenant_isolation usada em todo o resto do schema, sem
precisar de JOIN dentro da policy.
"""

import uuid

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TransacaoTag(Base):
    __tablename__ = "transacao_tags"

    transacao_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transacoes.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tags.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
