"""whatsapp_dominio.py — Funções puras da conversa do bot (sem I/O).

Isoladas para serem testáveis sem banco nem rede. O serviço (whatsapp_service)
orquestra estas funções com o estado persistido.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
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


def extrair_codigo(texto: str) -> str | None:
    m = re.search(r"\b(\d{6})\b", texto or "")
    return m.group(1) if m else None


def resumo_intencao(intencao: dict) -> str:
    tipo = intencao.get("tipo", "?")
    valor = intencao.get("valor", "?")
    descricao = intencao.get("descricao", "")
    data = intencao.get("data", "")
    return f"{tipo} de R$ {valor} — {descricao} ({data})"
