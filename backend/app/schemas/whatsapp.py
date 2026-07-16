"""whatsapp.py — Schemas Pydantic (v2) do fluxo de WhatsApp."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class PareamentoRequest(BaseModel):
    conta_padrao_id: uuid.UUID


class PareamentoResponse(BaseModel):
    codigo: str
    expira_em: datetime


class CanalStatus(BaseModel):
    conectado: bool
    telefone: str | None = None
    conta_padrao_id: uuid.UUID | None = None
    ativo: bool | None = None


class SimulacaoRequest(BaseModel):
    telefone: str = Field(min_length=1, max_length=30)
    texto: str = Field(min_length=1, max_length=1000)


class SimulacaoResponse(BaseModel):
    resposta: str
