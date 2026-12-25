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
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


def _normaliza_nome_tag(nome: str) -> str:
    """Trim + lowercase — 'Viagem' e 'viagem' resolvem para a mesma tag."""
    nome = nome.strip().lower()
    if not (1 <= len(nome) <= 40):
        raise ValueError("nome da tag deve ter entre 1 e 40 caracteres.")
    return nome


class _TagsMixin(BaseModel):
    """Campo `tags` compartilhado por TransacaoCreate e TransferenciaCreate:
    resolução híbrida (get-or-create por nome) — nunca 404, diferente de
    conta/categoria. Normalizado (trim + lowercase) e deduplicado aqui."""

    tags: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _normaliza_tags(cls, v: list[str]) -> list[str]:
        normalizados = [_normaliza_nome_tag(t) for t in v]
        return list(dict.fromkeys(normalizados))  # dedupe preservando ordem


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


class ContaCreate(BaseModel):
    """Payload de POST /contas. Campos de cartão (`limite`, `dia_fechamento`,
    `dia_vencimento`) são obrigatórios sse `tipo='cartao_credito'` e proibidos
    nos demais tipos — mesma regra da CHECK `ck_contas_campos_cartao` do
    banco, validada aqui pra devolver 422 legível em vez de estourar
    IntegrityError (500) na constraint."""

    # Espaços nas pontas saem antes da validação: "   " vira "" e dá 422, e
    # "Nubank " não escapa da unicidade por nome.
    nome: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    tipo: Literal["corrente", "poupanca", "carteira", "cartao_credito"]
    saldo_inicial: float = 0
    limite: float | None = None
    dia_fechamento: int | None = Field(None, ge=1, le=28)
    dia_vencimento: int | None = Field(None, ge=1, le=28)

    @model_validator(mode="after")
    def _valida_campos_de_cartao(self):
        campos_cartao = (self.limite, self.dia_fechamento, self.dia_vencimento)
        if self.tipo == "cartao_credito":
            if any(c is None for c in campos_cartao):
                raise ValueError(
                    "limite, dia_fechamento e dia_vencimento são obrigatórios "
                    "para tipo='cartao_credito'."
                )
        elif any(c is not None for c in campos_cartao):
            raise ValueError(
                "limite, dia_fechamento e dia_vencimento só são permitidos "
                "para tipo='cartao_credito'."
            )
        return self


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
    tags: list[str] = Field(default_factory=list)


class TransacaoCreate(_TagsMixin):
    """Payload de POST /transacoes. MVP: só despesa/receita (o form
    não modela transferência ainda). `conta`/`categoria` vêm por NOME — mesmo
    formato do TransacaoResponse — e são resolvidos para id no backend, sob
    RLS, dentro do próprio tenant. `sentido` não é aceito: é derivado de
    `tipo` (despesa -> saida, receita -> entrada). `tags` (campo de
    _TagsMixin) é resolvido de forma híbrida (get-or-create por nome)."""

    tipo: Literal["despesa", "receita"]
    descricao: str = Field(min_length=1, max_length=200)
    valor: float = Field(gt=0)
    data: date
    conta: str = Field(min_length=1)
    categoria: str | None = None


class TransferenciaCreate(_TagsMixin):
    """Payload de POST /transacoes/transferencia. Cria 2 linhas em `transacoes`
    (mesmo `transferencia_id`, `conta_origem` saida / `conta_destino`
    entrada) — nunca tem categoria (mover dinheiro entre contas próprias não
    é receita nem despesa). `tags` (campo de _TagsMixin) se aplica às duas
    pernas."""

    conta_origem: str = Field(min_length=1)
    conta_destino: str = Field(min_length=1)
    valor: float = Field(gt=0)
    data: date
    descricao: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _contas_diferentes(self):
        if self.conta_origem == self.conta_destino:
            raise ValueError("conta_origem e conta_destino devem ser diferentes.")
        return self


class ResumoFinanceiroResponse(BaseModel):
    """GET /dashboard — resumo do mês corrente. Exclui sempre
    tipo='transferencia' (senão infla os dois lados da soma)."""

    model_config = ConfigDict(from_attributes=True)

    receitas: float
    despesas: float
    resultado: float
    quantidade: int


class OrcamentoResponse(BaseModel):
    """GET /orcamentos. Não há campo `nome` próprio na tabela orcamentos —
    `nome` e `categoria` carregam o mesmo valor (nome da categoria vinculada),
    mantidos como dois campos para casar com o contrato pedido. `usado` é a
    soma das despesas da categoria no período (ano/mes) do orçamento.
    `status`: ok (<80%), alerta (80-100%), estourado (>100%)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str
    categoria: str
    limite: float
    usado: float
    disponivel: float
    percentual: float
    status: Literal["ok", "alerta", "estourado"]


class OrcamentoCreate(BaseModel):
    """Payload de POST /orcamentos. `categoria` vem por NOME (mesmo padrão de
    `conta`/`categoria` em transações), resolvida para `categoria_id` sob RLS.
    Só aceita categoria `tipo='despesa'` — orçamento é teto de gasto."""

    categoria: str = Field(min_length=1)
    ano: int = Field(ge=2000, le=2100)
    mes: int = Field(ge=1, le=12)
    limite: float = Field(gt=0)


class RelatorioCategoriaResponse(BaseModel):
    """GET /relatorios — total gasto/recebido por categoria num período
    (granularidade mes/trimestre/ano). Sempre exclui tipo='transferencia'.
    `categoria=None` agrupa transações sem categoria vinculada. `cor` é a cor
    da categoria vinculada (None quando sem categoria ou sem cor)."""

    model_config = ConfigDict(from_attributes=True)

    categoria: str | None
    cor: str | None
    tipo: Literal["despesa", "receita"]
    total: float
    quantidade: int


class EvolucaoMensalResponse(BaseModel):
    """GET /relatorios/evolucao — série dos últimos 12 meses (mês corrente −11
    até o corrente). Receitas e despesas somadas por mês; transferência
    excluída. Meses sem transação vêm com 0."""

    ano: int
    mes: int
    receitas: float
    despesas: float


class InsightResponse(BaseModel):
    """GET /relatorios/insights — leituras do mês corrente, texto pronto.
    `tom`: positivo (bom), ambar (atenção), negativo (ruim)."""

    titulo: str
    descricao: str
    tom: Literal["positivo", "ambar", "negativo"]


class TagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nome: str


class TagCreate(BaseModel):
    """Payload de POST /tags. `nome` é normalizado (trim + lowercase) antes de
    gravar — evita 'Viagem' e 'viagem' virarem tags diferentes."""

    nome: str = Field(min_length=1, max_length=40)

    @field_validator("nome")
    @classmethod
    def _valida_nome(cls, v: str) -> str:
        return _normaliza_nome_tag(v)


class TagUpdate(BaseModel):
    """Payload de PUT /tags/{id}. Mesma normalização de TagCreate."""

    nome: str = Field(min_length=1, max_length=40)

    @field_validator("nome")
    @classmethod
    def _valida_nome(cls, v: str) -> str:
        return _normaliza_nome_tag(v)
