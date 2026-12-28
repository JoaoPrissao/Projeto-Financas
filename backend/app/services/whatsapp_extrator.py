"""whatsapp_extrator.py — Interface de extração de transações + implementações.

O serviço de conversa depende só da interface `Extrator`. Em produção usa a API
de LLM (OpenAI, structured outputs); nos testes usa `ExtratorFake`
(determinístico, sem rede).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, DecimalException
from typing import Callable, Literal, Protocol

from fastapi import HTTPException, status
from pydantic import BaseModel

from app.core.config import settings


# ─── Contrato ─────────────────────────────────
@dataclass
class ContextoExtracao:
    categorias: list[dict]  # [{"nome": str, "tipo": "despesa"|"receita"}]
    conta_padrao: str
    hoje: date
    contas: list[dict] = field(default_factory=list)  # ativas: [{"nome": str}]


@dataclass
class IntencaoExtraida:
    tipo: str            # "despesa" | "receita"
    valor: str           # decimal serializado com 2 casas (ex.: "50.00")
    descricao: str
    categoria: str | None
    data: str            # "YYYY-MM-DD"
    conta: str | None = None  # conta citada na fala; None = conta padrão do canal


@dataclass
class ResultadoExtracao:
    entendeu: bool
    intencao: IntencaoExtraida | None = None


class Extrator(Protocol):
    async def extrair(
        self, texto: str, contexto: ContextoExtracao
    ) -> ResultadoExtracao: ...


class ErroExtracao(Exception):
    """Motivo estável de falha que o worker pode registrar sem conteúdo externo."""

    def __init__(self, codigo: str, *, transitorio: bool):
        super().__init__(codigo)
        self.codigo = codigo
        self.transitorio = transitorio


def _valor_2dp(bruto: str | float) -> str:
    return str(Decimal(str(bruto)).quantize(Decimal("0.01")))


# ─── Fake (testes) ────────────────────────────
class ExtratorFake:
    """Regras mínimas para exercitar a máquina de estado sem rede."""

    _DESPESA = re.compile(r"\b(gastei|paguei|comprei)\s+(\d+(?:[.,]\d+)?)")
    _RECEITA = re.compile(r"\b(recebi|ganhei)\s+(\d+(?:[.,]\d+)?)")

    def __init__(self, conta: str | None = None, categoria: str | None = None) -> None:
        # O fake não interpreta nomes: devolve o que o teste configurou.
        self._conta = conta
        self._categoria = categoria

    async def extrair(
        self, texto: str, contexto: ContextoExtracao
    ) -> ResultadoExtracao:
        baixo = texto.lower()
        for tipo, padrao in (("despesa", self._DESPESA), ("receita", self._RECEITA)):
            m = padrao.search(baixo)
            if m:
                valor = _valor_2dp(m.group(2).replace(",", "."))
                return ResultadoExtracao(
                    entendeu=True,
                    intencao=IntencaoExtraida(
                        tipo=tipo,
                        valor=valor,
                        descricao=texto[:200],
                        categoria=self._categoria,
                        data=contexto.hoje.isoformat(),
                        conta=self._conta,
                    ),
                )
        return ResultadoExtracao(entendeu=False)


# ─── OpenAI (produção) ────────────────────────
class _SaidaLLM(BaseModel):
    entendeu: bool
    tipo: Literal["despesa", "receita"] | None = None
    valor: float | None = None
    descricao: str | None = None
    categoria: str | None = None
    data: str | None = None  # "YYYY-MM-DD"
    conta: str | None = None


def _prompt_sistema(contexto: ContextoExtracao) -> str:
    nomes = ", ".join(
        f"{c['nome']} ({c['tipo']})" for c in contexto.categorias
    ) or "nenhuma"
    prompt = (
        "Você extrai UMA transação financeira de uma mensagem em português. "
        "Se a mensagem não descreve um gasto ou recebimento, responda "
        "entendeu=false. Caso contrário, entendeu=true e preencha: tipo "
        "('despesa' ou 'receita'), valor (número positivo), descricao (curta), "
        "categoria (escolha UMA da lista, pelo nome exato, ou null), data "
        "(YYYY-MM-DD; use a data de hoje se não houver menção). "
        f"Hoje é {contexto.hoje.isoformat()}. "
        f"Categorias disponíveis: {nomes}. "
        f"Conta padrão: {contexto.conta_padrao}."
    )
    if contexto.contas:
        contas = ", ".join(c["nome"] for c in contexto.contas)
        prompt += (
            f" Contas ativas: {contas}. Preencha conta (pelo nome exato da lista) "
            "somente se a mensagem citar uma delas (ex.: 'no Nubank'); "
            "se não citar nenhuma, conta=null."
        )
    return prompt


class ExtratorOpenAI:
    def __init__(self, api_key: str, model: str, *, modo_worker: bool = False) -> None:
        from openai import AsyncOpenAI

        opcoes = {"max_retries": 0} if modo_worker else {}
        self._client = AsyncOpenAI(api_key=api_key, **opcoes)
        self._model = model
        self._modo_worker = modo_worker

    async def extrair(
        self, texto: str, contexto: ContextoExtracao
    ) -> ResultadoExtracao:
        try:
            completion = await self._client.chat.completions.parse(
                model=self._model,
                temperature=0,
                messages=[
                    {"role": "system", "content": _prompt_sistema(contexto)},
                    {"role": "user", "content": texto},
                ],
                response_format=_SaidaLLM,
            )
            parsed = completion.choices[0].message.parsed
        except Exception as erro:
            if self._modo_worker:
                raise _classificar_falha(erro) from None
            return ResultadoExtracao(entendeu=False)

        if parsed is None:
            if self._modo_worker:
                raise ErroExtracao("extrator_resposta_invalida", transitorio=False)
            return ResultadoExtracao(entendeu=False)
        if not parsed.entendeu:
            return ResultadoExtracao(entendeu=False)

        if parsed.tipo is None or parsed.valor is None or parsed.valor <= 0:
            if self._modo_worker:
                raise ErroExtracao("extrator_resposta_invalida", transitorio=False)
            return ResultadoExtracao(entendeu=False)

        descricao = (parsed.descricao or "").strip()[:200] or "Registro via WhatsApp"
        data = parsed.data or contexto.hoje.isoformat()
        try:
            valor = _valor_2dp(parsed.valor)
            if self._modo_worker and (not Decimal(valor).is_finite() or Decimal(valor) <= 0):
                raise ValueError
            if self._modo_worker:
                data = date.fromisoformat(data).isoformat()
        except (ValueError, DecimalException):
            if self._modo_worker:
                raise ErroExtracao("extrator_resposta_invalida", transitorio=False) from None
            return ResultadoExtracao(entendeu=False)

        return ResultadoExtracao(
            entendeu=True,
            intencao=IntencaoExtraida(
                tipo=parsed.tipo,
                valor=valor,
                descricao=descricao,
                categoria=(parsed.categoria or None),
                data=data,
                conta=((parsed.conta or "").strip()[:120] or None),
            ),
        )


def _classificar_falha(erro: Exception) -> ErroExtracao:
    from openai import APIConnectionError, APIStatusError, APITimeoutError

    if isinstance(erro, (APITimeoutError, TimeoutError)):
        return ErroExtracao("extrator_timeout", transitorio=True)
    if isinstance(erro, APIConnectionError):
        return ErroExtracao("extrator_indisponivel", transitorio=True)
    if isinstance(erro, APIStatusError):
        status_code = erro.status_code
        if status_code in (401, 403, 404) or erro.code == "insufficient_quota":
            return ErroExtracao("extrator_configuracao", transitorio=False)
        if status_code in (408, 409, 429) or status_code >= 500:
            return ErroExtracao("extrator_indisponivel", transitorio=True)
    return ErroExtracao("extrator_resposta_invalida", transitorio=False)


def get_extrator_worker() -> Extrator:
    """Factory lazy para o runtime da fila, com os retries sob controle do worker."""
    if not settings.OPENAI_API_KEY:
        raise ErroExtracao("extrator_configuracao", transitorio=False)
    return ExtratorOpenAI(settings.OPENAI_API_KEY, settings.OPENAI_MODEL, modo_worker=True)


def get_extrator() -> Extrator:
    """Dependency FastAPI: o extrator de produção. Os testes sobrescrevem."""
    if not settings.OPENAI_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Extrator LLM não configurado.",
        )
    return ExtratorOpenAI(settings.OPENAI_API_KEY, settings.OPENAI_MODEL)


def get_criar_extrator() -> Callable[[], "Extrator"]:
    """Dependency FastAPI: devolve a *factory* (não instancia nada aqui).

    O serviço só chama a factory quando vai de fato extrair — assim o
    onboarding nunca exige a OPENAI_API_KEY. Os testes sobrescrevem esta
    dependency para injetar um fake.
    """
    return get_extrator
