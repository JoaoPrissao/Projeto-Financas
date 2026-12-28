"""whatsapp_dominio.py — Funções puras da conversa do bot (sem I/O).

Isoladas para serem testáveis sem banco nem rede. O serviço (whatsapp_service)
orquestra estas funções com o estado persistido.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass
from typing import Literal

_SENTIDO_POR_TIPO = {"despesa": "saida", "receita": "entrada"}

_AFIRMA = {"sim", "s", "ok", "okay", "isso", "confirma", "confirmar", "pode", "claro", "👍"}
_NEGA = {"nao", "n", "cancela", "cancelar", "errado", "nega", "negativo"}


def _sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normaliza_telefone(bruto: str) -> str:
    return re.sub(r"\D", "", bruto or "")


def classificar_confirmacao(texto: str) -> Literal["sim", "nao", "outra"]:
    palavras = set(_sem_acento((texto or "").lower()).split())
    if palavras & _AFIRMA:
        return "sim"
    if palavras & _NEGA:
        return "nao"
    return "outra"


def derivar_sentido(tipo: str) -> str:
    return _SENTIDO_POR_TIPO[tipo]


def mapear_categoria(
    nome: str | None, tipo: str, categorias: list[dict]
) -> uuid.UUID | None:
    if not nome:
        return None
    alvo = _sem_acento(nome.strip().lower())
    for cat in categorias:
        if cat["tipo"] == tipo and _sem_acento(cat["nome"].strip().lower()) == alvo:
            return cat["id"]
    return None


@dataclass(frozen=True)
class Resolucao:
    """Resultado de casar uma menção com os nomes reais.

    `unica`: `escolhido` é o candidato; `ambigua`: `opcoes` lista os que casaram;
    `ausente`: nada casou (ou a menção veio vazia).
    """

    status: Literal["unica", "ambigua", "ausente"]
    escolhido: dict | None = None
    opcoes: tuple[dict, ...] = ()


def _palavras(texto: str) -> list[str]:
    return re.sub(r"[^a-z0-9]+", " ", _sem_acento(texto.lower())).split()


def resolver_nome(nome: str | None, candidatos: list[dict]) -> Resolucao:
    """Casa `nome` com `candidatos` ([{"id", "nome", ...}]) sem I/O.

    Ordem: igualdade exata (normalizada) vence; senão, todas as palavras da menção
    contidas no nome do candidato, em qualquer ordem. Um resultado é única, mais de
    um é ambígua e nenhum é ausente.
    """
    alvo = _palavras(nome or "")
    if not alvo:
        return Resolucao("ausente")

    exatos = [c for c in candidatos if _palavras(c["nome"]) == alvo]
    achados = exatos or [
        c for c in candidatos if set(alvo) <= set(_palavras(c["nome"]))
    ]
    if not achados:
        return Resolucao("ausente")
    if len(achados) == 1:
        return Resolucao("unica", escolhido=achados[0])
    return Resolucao("ambigua", opcoes=tuple(achados))


def extrair_codigo(texto: str) -> str | None:
    m = re.search(r"\b(\d{6})\b", texto or "")
    return m.group(1) if m else None


def resumo_intencao(intencao: dict) -> str:
    tipo = intencao.get("tipo", "?")
    valor = intencao.get("valor", "?")
    descricao = intencao.get("descricao", "")
    data = intencao.get("data", "")
    resumo = f"{tipo} de R$ {valor} — {descricao} ({data})"
    # Pendências antigas (anteriores à 2c) não têm conta resolvida e mantêm o formato.
    if intencao.get("conta_nome"):
        categoria = intencao.get("categoria_nome") or "sem categoria"
        resumo += f" — conta {intencao['conta_nome']} · {categoria}"
    return resumo
