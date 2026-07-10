"""
financeiro.py — Schemas de resposta dos recursos de negócio.

Alinhados ao contrato que o frontend já modela em
`frontend/src/types/financeiro.ts`:
- Transação: id, tipo, descricao, valor, categoria (nome), conta (nome), data.
  `categoria_id`/`conta_id` são extras para a evolução (edição/criação).
- Valores monetários viajam como number (float, 2 casas); datas como "YYYY-MM-DD".
"""

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class CategoriaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    nome: str
    tipo: str  # despesa | receita
    cor: str | None = None
    icone: str | None = None
    # tenant_id IS NULL -> categoria global (seed do sistema, read-only).
    is_global: bool = Field(alias="global")


class ContaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    tipo: str  # corrente | poupanca | carteira | cartao_credito
    saldo: float  # derivado: saldo_inicial + Σ(entrada - saida)
    limite: float | None = None
    dia_fechamento: int | None = None
    dia_vencimento: int | None = None
    ativo: bool


class TransacaoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo: str  # despesa | receita | transferencia
    descricao: str
    valor: float
    categoria: str | None = None  # nome da categoria (pode ser nula)
    conta: str  # nome da conta
    data: date
    categoria_id: uuid.UUID | None = None
    conta_id: uuid.UUID
