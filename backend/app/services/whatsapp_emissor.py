"""whatsapp_emissor.py — Envio de mensagens de saída (Graph API) + fake.

Interface provider-agnostic, no molde do Extrator. O adapter real usa httpx
e classifica o desfecho do POST sem levantar exceção em falhas de rede ou
resposta; o fake registra os envios e executa um roteiro opcional nos testes.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Protocol
from uuid import uuid4

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

ACEITO = "aceito"
REJEICAO_TEMPORARIA = "rejeicao_temporaria"
PERMANENTE = "permanente"
INCERTO = "incerto"

_MAX_ID_EXTERNO = 512
_MAX_RETRY_AFTER_SEGUNDOS = 86400
_CODIGOS_PAYLOAD_INVALIDO = frozenset({100, 131008, 131009})


@dataclass(frozen=True)
class ResultadoEnvio:
    desfecho: str
    motivo: str
    id_externo: str | None = None
    retry_after: timedelta | None = None


class EmissorWhatsapp(Protocol):
    async def enviar(
        self, telefone: str, texto: str, *, prazo_segundos: float = 10.0
    ) -> ResultadoEnvio: ...


class EmissorFake:
    """Registra os envios em memória (testes)."""

    def __init__(
        self,
        roteiro: list[ResultadoEnvio | BaseException] | None = None,
    ) -> None:
        self.enviados: list[tuple[str, str]] = []
        self.prazos: list[float] = []
        self._roteiro: list[ResultadoEnvio | BaseException] = (
            list(roteiro) if roteiro is not None else []
        )

    async def enviar(
        self, telefone: str, texto: str, *, prazo_segundos: float = 10.0
    ) -> ResultadoEnvio:
        self.enviados.append((telefone, texto))
        self.prazos.append(prazo_segundos)
        if self._roteiro:
            proximo = self._roteiro.pop(0)
            if isinstance(proximo, BaseException):
                raise proximo
            return proximo
        return ResultadoEnvio(ACEITO, "aceito", id_externo=f"fake-{uuid4()}")


def _extrair_json(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except (ValueError, TypeError):
        return None


def _extrair_id_externo(dados: Any) -> str | None:
    if not isinstance(dados, dict):
        return None
    mensagens = dados.get("messages")
    if not isinstance(mensagens, list) or not mensagens:
        return None
    primeira = mensagens[0]
    if not isinstance(primeira, dict):
        return None
    id_externo = primeira.get("id")
    if not isinstance(id_externo, str):
        return None
    if not (1 <= len(id_externo) <= _MAX_ID_EXTERNO):
        return None
    if not all(0x21 <= ord(ch) <= 0x7E for ch in id_externo):
        return None
    return id_externo


def _extrair_codigo_erro(dados: Any) -> int | None:
    if not isinstance(dados, dict):
        return None
    erro = dados.get("error")
    if not isinstance(erro, dict):
        return None
    codigo = erro.get("code")
    if isinstance(codigo, int) and not isinstance(codigo, bool):
        return codigo
    return None


def _ler_retry_after(
    resp: httpx.Response,
    relogio: Callable[[], datetime],
) -> timedelta | None:
    bruto = resp.headers.get("Retry-After")
    if bruto is None:
        return None
    valor = bruto.strip()
    if not valor:
        return None

    if valor.isascii() and valor.isdigit():
        segundos = int(valor)
        if segundos > _MAX_RETRY_AFTER_SEGUNDOS:
            return None
        return timedelta(seconds=segundos)

    try:
        data = parsedate_to_datetime(valor)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None

    if data is None or data.tzinfo is None or data.utcoffset() != timedelta(0):
        return None

    agora = relogio()
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=timezone.utc)
    delta = data - agora
    return delta if delta > timedelta(0) else timedelta(0)


def _registrar_e_devolver(
    resultado: ResultadoEnvio, *, status_http: int | None
) -> ResultadoEnvio:
    if resultado.desfecho != ACEITO:
        if status_http is None:
            logger.warning("whatsapp_envio motivo=%s", resultado.motivo)
        else:
            logger.warning(
                "whatsapp_envio motivo=%s status=%d",
                resultado.motivo,
                status_http,
            )
    return resultado


class EmissorGraphApi:
    def __init__(
        self,
        token: str,
        phone_number_id: str,
        api_version: str,
        *,
        transporte: httpx.AsyncBaseTransport | None = None,
        relogio: Callable[[], datetime] | None = None,
    ) -> None:
        self._token = token
        self._phone_number_id = phone_number_id
        self._api_version = api_version
        self._transporte = transporte
        self._relogio = relogio or (lambda: datetime.now(timezone.utc))

    async def enviar(
        self, telefone: str, texto: str, *, prazo_segundos: float = 10.0
    ) -> ResultadoEnvio:
        url = (
            f"https://graph.facebook.com/{self._api_version}"
            f"/{self._phone_number_id}/messages"
        )
        try:
            async with asyncio.timeout(prazo_segundos):
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(prazo_segundos),
                    follow_redirects=False,
                    transport=self._transporte,
                ) as client:
                    resp = await client.post(
                        url,
                        headers={"Authorization": f"Bearer {self._token}"},
                        json={
                            "messaging_product": "whatsapp",
                            "to": telefone,
                            "type": "text",
                            "text": {"body": texto},
                        },
                    )
        except (httpx.PoolTimeout, httpx.ConnectTimeout, httpx.ConnectError):
            return _registrar_e_devolver(
                ResultadoEnvio(REJEICAO_TEMPORARIA, "falha_pre_envio"),
                status_http=None,
            )
        except httpx.TransportError:
            return _registrar_e_devolver(
                ResultadoEnvio(INCERTO, "transporte_incerto"),
                status_http=None,
            )
        except TimeoutError:
            return _registrar_e_devolver(
                ResultadoEnvio(INCERTO, "prazo_esgotado"),
                status_http=None,
            )
        except httpx.HTTPError:
            return _registrar_e_devolver(
                ResultadoEnvio(INCERTO, "resposta_nao_reconhecida"),
                status_http=None,
            )

        resultado = self._classificar_resposta(resp)
        return _registrar_e_devolver(resultado, status_http=resp.status_code)

    def _classificar_resposta(self, resp: httpx.Response) -> ResultadoEnvio:
        status = resp.status_code
        dados = _extrair_json(resp)

        if 200 <= status <= 299:
            id_externo = _extrair_id_externo(dados)
            if id_externo is not None:
                return ResultadoEnvio(
                    desfecho=ACEITO,
                    motivo="aceito",
                    id_externo=id_externo,
                )
            return ResultadoEnvio(
                desfecho=INCERTO,
                motivo="resposta_incompleta",
            )

        codigo_erro = _extrair_codigo_erro(dados)

        if status == 429 or codigo_erro == 130429:
            return ResultadoEnvio(
                desfecho=REJEICAO_TEMPORARIA,
                motivo="limite_taxa",
                retry_after=_ler_retry_after(resp, self._relogio),
            )

        if codigo_erro == 131056:
            return ResultadoEnvio(
                desfecho=REJEICAO_TEMPORARIA,
                motivo="limite_par",
                retry_after=_ler_retry_after(resp, self._relogio),
            )

        if codigo_erro == 131047:
            return ResultadoEnvio(
                desfecho=PERMANENTE,
                motivo="janela_encerrada",
            )

        if codigo_erro == 190 or status in (401, 403):
            return ResultadoEnvio(
                desfecho=PERMANENTE,
                motivo="autenticacao",
            )

        if codigo_erro in _CODIGOS_PAYLOAD_INVALIDO or (
            status in (400, 404) and codigo_erro is not None
        ):
            return ResultadoEnvio(
                desfecho=PERMANENTE,
                motivo="payload_invalido",
            )

        if 400 <= status <= 499 and codigo_erro is not None:
            return ResultadoEnvio(
                desfecho=PERMANENTE,
                motivo="rejeicao_generica",
            )

        if 300 <= status <= 399:
            return ResultadoEnvio(
                desfecho=INCERTO,
                motivo="redirecionamento",
            )

        if 500 <= status <= 599:
            return ResultadoEnvio(
                desfecho=INCERTO,
                motivo="servidor_ambiguo",
            )

        return ResultadoEnvio(
            desfecho=INCERTO,
            motivo="resposta_nao_reconhecida",
        )


def get_emissor() -> EmissorWhatsapp:
    """Dependency FastAPI: o emissor real. Os testes sobrescrevem com o fake."""
    if not settings.WHATSAPP_TOKEN or not settings.WHATSAPP_PHONE_NUMBER_ID:
        raise RuntimeError("Emissor WhatsApp não configurado.")
    return EmissorGraphApi(
        token=settings.WHATSAPP_TOKEN,
        phone_number_id=settings.WHATSAPP_PHONE_NUMBER_ID,
        api_version=settings.WHATSAPP_API_VERSION,
    )
