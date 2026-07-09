"""
tenant.py — O "workspace" (unidade de isolamento multi-tenant).

Hoje 1 usuário por tenant; modelado para múltiplos usuários no futuro.
Todas as tabelas de dados referenciam tenant_id e são filtradas por RLS.
"""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Tenant(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "tenants"

    nome: Mapped[str] = mapped_column(String(120), nullable=False)
