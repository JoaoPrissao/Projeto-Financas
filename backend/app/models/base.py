"""
base.py — Mixins reutilizáveis para os models.

UUIDMixin: PK UUID gerada pelo Postgres (gen_random_uuid(), nativo no PG16).
TimestampMixin: created_at/updated_at em TIMESTAMPTZ, preenchidos pelo banco.

Todos os models herdam de Base (app.core.database) + estes mixins.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class UUIDMixin:
    """Chave primária UUID gerada no banco."""

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )


class TimestampMixin:
    """Carimbos de criação e atualização (TIMESTAMPTZ)."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
