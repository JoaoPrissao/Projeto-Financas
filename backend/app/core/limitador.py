"""
limitador.py — Limite de tentativas em memória (SEG-01, plano 06-04).

Janela fixa por chave, guardada num `dict` do processo: `{chave: (inicio, contagem)}`.
Os métodos são síncronos e sem `await`, então são atômicos no event loop e dispensam
lock. Sem dependência nova, sem tabela.

Teto de chaves: com o `dict` cheio, uma chave nova primeiro varre as expiradas e,
se ainda não couber, descarta a mais antiga. Chaves aleatórias não enchem a memória.

Limite conhecido (T-06-13): o estado é do processo. Não é compartilhado entre
workers e zera no restart. Hoje há um processo só; se o OPS-02 subir vários, a troca
por Redis/banco não muda quem chama (`bloqueado`, `registrar`, `zerar`).
"""

import math
import time
from typing import Callable

from fastapi import HTTPException, status

from app.core.config import settings

MSG_LOGIN_BLOQUEADO = "Muitas tentativas de login. Tente novamente mais tarde."
MSG_SIGNUP_BLOQUEADO = (
    "Muitos cadastros a partir deste endereço. Tente novamente mais tarde."
)


class LimitadorJanela:
    def __init__(
        self,
        limite: int,
        janela_segundos: int,
        max_chaves: int = 10_000,
        relogio: Callable[[], float] = time.monotonic,
    ):
        self.limite = limite
        self.janela = janela_segundos
        self.max_chaves = max_chaves
        self.relogio = relogio
        self._chaves: dict[str, tuple[float, int]] = {}

    def __len__(self) -> int:
        return len(self._chaves)

    def _expirada(self, inicio: float, agora: float) -> bool:
        return agora - inicio >= self.janela

    def bloqueado(self, chave: str) -> int:
        """Segundos até liberar (teto, mínimo 1); 0 se a chave não está bloqueada."""
        entrada = self._chaves.get(chave)
        if entrada is None:
            return 0
        inicio, contagem = entrada
        agora = self.relogio()
        if self._expirada(inicio, agora) or contagem < self.limite:
            return 0
        faltam = self.janela - (agora - inicio)
        return max(1, math.ceil(faltam))

    def registrar(self, chave: str) -> None:
        """Conta uma ocorrência; abre nova janela se a anterior expirou."""
        agora = self.relogio()
        entrada = self._chaves.get(chave)
        if entrada is not None and not self._expirada(entrada[0], agora):
            self._chaves[chave] = (entrada[0], entrada[1] + 1)
            return
        # Chave nova ou janela vencida: reentra no fim, para a ordem seguir o início.
        self._chaves.pop(chave, None)
        if len(self._chaves) >= self.max_chaves:
            self._abrir_espaco(agora)
        self._chaves[chave] = (agora, 1)

    def _abrir_espaco(self, agora: float) -> None:
        for k in [k for k, (i, _) in self._chaves.items() if self._expirada(i, agora)]:
            del self._chaves[k]
        while len(self._chaves) >= self.max_chaves:
            del self._chaves[next(iter(self._chaves))]

    def zerar(self, chave: str) -> None:
        self._chaves.pop(chave, None)

    def limpar(self) -> None:
        self._chaves.clear()


def erro_429(segundos: int, mensagem: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=mensagem,
        headers={"Retry-After": str(segundos)},
    )


# Login: por e-mail normalizado, contando só falhas. Signup: por IP, todo pedido.
limitador_login = LimitadorJanela(
    settings.LIMITE_LOGIN_FALHAS, settings.LIMITE_LOGIN_JANELA_SEGUNDOS
)
limitador_signup = LimitadorJanela(
    settings.LIMITE_SIGNUP_POR_IP, settings.LIMITE_SIGNUP_JANELA_SEGUNDOS
)
