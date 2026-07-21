"""
Registro central dos models. Importar aqui garante que o Alembic autogenerate
enxergue todas as tabelas via Base.metadata.
"""

from app.models.canal_whatsapp import CanalWhatsapp
from app.models.codigo_pareamento import CodigoPareamento
from app.models.categoria import Categoria
from app.models.conta import Conta
from app.models.conversa_bot import ConversaBot
from app.models.fatura import Fatura
from app.models.mensagem_whatsapp_processada import MensagemWhatsappProcessada
from app.models.orcamento import Orcamento
from app.models.parcelamento import Parcelamento
from app.models.recorrencia import Recorrencia
from app.models.tag import Tag
from app.models.tenant import Tenant
from app.models.transacao import Transacao
from app.models.transacao_tag import TransacaoTag
from app.models.usuario import Usuario

__all__ = [
    "Tenant", "Usuario", "Conta", "Categoria",
    "Parcelamento", "Recorrencia", "Fatura", "Transacao", "Orcamento",
    "Tag", "TransacaoTag",
    "CanalWhatsapp", "CodigoPareamento", "ConversaBot",
    "MensagemWhatsappProcessada",
]
