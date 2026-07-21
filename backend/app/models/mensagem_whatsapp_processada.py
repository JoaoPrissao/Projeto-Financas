"""mensagem_whatsapp_processada.py — Idempotência do webhook.

Registro global (sem tenant, sem RLS) dos message_id já processados. Existe só
para o Alembic autogenerate enxergar a tabela; o acesso em runtime é pela função
SECURITY DEFINER `whatsapp_registrar_mensagem`.
"""

from datetime import datetime

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class MensagemWhatsappProcessada(Base):
    __tablename__ = "mensagens_whatsapp_processadas"

    message_id: Mapped[str] = mapped_column(Text, primary_key=True)
    recebida_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
