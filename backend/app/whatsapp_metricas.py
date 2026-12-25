"""Contadores de cardinalidade fixa e logs sanitizados do worker de WhatsApp."""

from __future__ import annotations

import logging
import re

CONTADORES: tuple[str, ...] = (
    "admissao_lotes", "admissao_eventos", "admissao_reentrega",
    "admissao_saturacao", "admissao_descartados",
    "inbox_claim", "inbox_concluida", "inbox_terminal_com_causa", "inbox_reagendada",
    "envio_iniciado", "envio_aceito", "envio_reagendado", "envio_permanente",
    "envio_incerto", "envio_vinculo_invalido", "envio_lock_timeout",
    "envio_recuperado", "marcas_limpas",
)
GAUGES: tuple[str, ...] = ("inbox_idade_segundos", "inbox_tentativas", "envio_tentativas")

CAUSA_RE = re.compile(r"^[a-z0-9_]{1,64}$")


class Metricas:
    """Armazena contadores e gauges em memória com categorias fixas."""

    def __init__(self) -> None:
        self._contadores: dict[str, int] = {}
        self._gauges: dict[str, int] = {}
        self.zerar()

    def incrementar(self, nome: str, n: int = 1) -> None:
        if nome not in self._contadores:
            raise ValueError("Contador fora das categorias fixas")
        self._contadores[nome] += n

    def definir(self, nome: str, valor: int) -> None:
        if nome not in self._gauges:
            raise ValueError("Gauge fora das categorias fixas")
        self._gauges[nome] = valor

    def snapshot(self) -> dict[str, int]:
        return {**self._contadores, **self._gauges}

    def zerar(self) -> None:
        self._contadores = {nome: 0 for nome in CONTADORES}
        self._gauges = {nome: 0 for nome in GAUGES}


metricas = Metricas()


def causa_segura(causa: str | None) -> str:
    if causa is None:
        return "nenhuma"
    if isinstance(causa, str) and CAUSA_RE.fullmatch(causa):
        return causa
    return "desconhecida"


def registrar(
    logger: logging.Logger,
    nome: str,
    *,
    id_interno: object | None = None,
    causa: str | None = None,
    n: int = 1,
    nivel: int = logging.INFO,
) -> None:
    metricas.incrementar(nome, n)
    identificador = str(id_interno) if id_interno is not None else "-"
    logger.log(
        nivel,
        "whatsapp_evento nome=%s id=%s causa=%s",
        nome,
        identificador or "-",
        causa_segura(causa),
    )
