"""whatsapp_extrator.py — Interface de extração de transações + implementações.

O serviço de conversa depende só da interface `Extrator`. Em produção usa a API
de LLM (OpenAI, structured outputs); nos testes usa `ExtratorFake`
(determinístico, sem rede).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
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


@dataclass
class IntencaoExtraida:
    tipo: str            # "despesa" | "receita"
    valor: str           # decimal serializado com 2 casas (ex.: "50.00")
    descricao: str
    categoria: str | None
    data: str            # "YYYY-MM-DD"


@dataclass
class ResultadoExtracao:
    entendeu: bool
    intencao: IntencaoExtraida | None = None


class Extrator(Protocol):
    async def extrair(
        self, texto: str, contexto: ContextoExtracao
    ) -> ResultadoExtracao: ...


def _valor_2dp(bruto: str | float) -> str:
    return str(Decimal(str(bruto)).quantize(Decimal("0.01")))


# ─── Fake (testes) ────────────────────────────
class ExtratorFake:
    """Regras mínimas para exercitar a máquina de estado sem rede."""

    _DESPESA = re.compile(r"\b(gastei|paguei|comprei)\s+(\d+(?:[.,]\d+)?)")
    _RECEITA = re.compile(r"\b(recebi|ganhei)\s+(\d+(?:[.,]\d+)?)")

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
                        categoria=None,
                        data=contexto.hoje.isoformat(),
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


def _prompt_sistema(contexto: ContextoExtracao) -> str:
    nomes = ", ".join(
        f"{c['nome']} ({c['tipo']})" for c in contexto.categorias
    ) or "nenhuma"
    return (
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


class ExtratorOpenAI:
    def __init__(self, api_key: str, model: str) -> None:
        from openai import AsyncOpenAI

        self._client = AsyncOpenAI(api_key=api_key)
        self._model = model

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
        except Exception:
            # Falha de rede/timeout/parse -> trata como "não entendi".
            return ResultadoExtracao(entendeu=False)

        if (
            parsed is None
            or not parsed.entendeu
            or parsed.tipo is None
            or parsed.valor is None
            or parsed.valor <= 0
        ):
            return ResultadoExtracao(entendeu=False)

        descricao = (parsed.descricao or "").strip()[:200] or "Registro via WhatsApp"
        return ResultadoExtracao(
            entendeu=True,
            intencao=IntencaoExtraida(
                tipo=parsed.tipo,
                valor=_valor_2dp(parsed.valor),
                descricao=descricao,
                categoria=(parsed.categoria or None),
                data=(parsed.data or contexto.hoje.isoformat()),
            ),
        )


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
