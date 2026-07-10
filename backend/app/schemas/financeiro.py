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
from typing import Literal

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


class TransacaoCreate(BaseModel):
    """Payload de POST /transacoes. MVP: só despesa/receita (o form
    não modela transferência ainda). `conta`/`categoria` vêm por NOME — mesmo
    formato do TransacaoResponse — e são resolvidos para id no backend, sob
    RLS, dentro do próprio tenant. `sentido` não é aceito: é derivado de
    `tipo` (despesa -> saida, receita -> entrada)."""

    tipo: Literal["despesa", "receita"]
    descricao: str = Field(min_length=1, max_length=200)
    valor: float = Field(gt=0)
    data: date
    conta: str = Field(min_length=1)
    categoria: str | None = None
