"""Emissor de saída: request Graph API, classificação de desfechos e fake."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.services.whatsapp_emissor import (
    ACEITO,
    INCERTO,
    PERMANENTE,
    REJEICAO_TEMPORARIA,
    EmissorFake,
    EmissorGraphApi,
    ResultadoEnvio,
)

_SLUG_RE = re.compile(r"^[a-z0-9_]+$")
_RELOGIO_FIXO = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)


def _emissor_com_handler(
    handler,
    *,
    token: str = "TKN",
    relogio=None,
) -> EmissorGraphApi:
    return EmissorGraphApi(
        token=token,
        phone_number_id="PNID",
        api_version="v22.0",
        transporte=httpx.MockTransport(handler),
        relogio=relogio or (lambda: _RELOGIO_FIXO),
    )


async def test_fake_registra_envio():
    emissor = EmissorFake()
    resultado = await emissor.enviar("5511998887789", "Registrado ✓")
    assert emissor.enviados == [("5511998887789", "Registrado ✓")]
    assert emissor.prazos == [10.0]
    assert resultado.desfecho == ACEITO
    assert resultado.motivo == "aceito"
    assert resultado.id_externo is not None
    assert resultado.id_externo.startswith("fake-")
    assert resultado.retry_after is None


async def test_fake_roteiro_e_prazos():
    esperado_temp = ResultadoEnvio(
        REJEICAO_TEMPORARIA,
        "limite_taxa",
        retry_after=timedelta(seconds=12),
    )
    emissor = EmissorFake(
        roteiro=[
            esperado_temp,
            RuntimeError("queda simulada"),
        ]
    )

    primeiro = await emissor.enviar("5511000000001", "msg 1", prazo_segundos=3.5)
    assert primeiro == esperado_temp

    with pytest.raises(RuntimeError, match="queda simulada"):
        await emissor.enviar("5511000000002", "msg 2", prazo_segundos=7.0)

    terceiro = await emissor.enviar("5511000000003", "msg 3")
    assert terceiro.desfecho == ACEITO
    assert terceiro.motivo == "aceito"
    assert terceiro.id_externo is not None
    assert terceiro.id_externo.startswith("fake-")

    assert emissor.enviados == [
        ("5511000000001", "msg 1"),
        ("5511000000002", "msg 2"),
        ("5511000000003", "msg 3"),
    ]
    assert emissor.prazos == [3.5, 7.0, 10.0]


async def test_graph_api_monta_a_request():
    requisicoes: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requisicoes.append(request)
        return httpx.Response(200, json={"messages": [{"id": "wamid.X"}]})

    emissor = _emissor_com_handler(handler, token="TKN")
    resultado = await emissor.enviar("5511998887789", "oi")

    assert len(requisicoes) == 1
    req = requisicoes[0]
    assert req.method == "POST"
    assert str(req.url) == "https://graph.facebook.com/v22.0/PNID/messages"
    assert req.headers["Authorization"] == "Bearer TKN"
    assert json.loads(req.content) == {
        "messaging_product": "whatsapp",
        "to": "5511998887789",
        "type": "text",
        "text": {"body": "oi"},
    }
    assert resultado == ResultadoEnvio(
        desfecho=ACEITO,
        motivo="aceito",
        id_externo="wamid.X",
        retry_after=None,
    )


def _levantar(exc: Exception):
    def _handler(_request: httpx.Request) -> httpx.Response:
        raise exc

    return _handler


def _responder(
    status: int,
    *,
    json_body=None,
    text: str | None = None,
    headers: dict[str, str] | None = None,
):
    def _handler(_request: httpx.Request) -> httpx.Response:
        if json_body is not None:
            return httpx.Response(status, json=json_body, headers=headers)
        if text is not None:
            return httpx.Response(status, text=text, headers=headers)
        return httpx.Response(status, headers=headers)

    return _handler


async def _handler_lento(_request: httpx.Request) -> httpx.Response:
    await asyncio.sleep(0.25)
    return httpx.Response(200, json={"messages": [{"id": "wamid.tarde"}]})


@pytest.mark.parametrize(
    ("handler", "prazo", "desfecho_esperado", "motivo_esperado", "id_esperado"),
    [
        # Falha pré-envio (nada foi transmitido)
        pytest.param(
            _levantar(httpx.PoolTimeout("pool")),
            10.0,
            REJEICAO_TEMPORARIA,
            "falha_pre_envio",
            None,
            id="pool_timeout",
        ),
        pytest.param(
            _levantar(httpx.ConnectTimeout("connect_timeout")),
            10.0,
            REJEICAO_TEMPORARIA,
            "falha_pre_envio",
            None,
            id="connect_timeout",
        ),
        pytest.param(
            _levantar(httpx.ConnectError("connect_error")),
            10.0,
            REJEICAO_TEMPORARIA,
            "falha_pre_envio",
            None,
            id="connect_error",
        ),
        # Outros TransportError -> transporte_incerto
        pytest.param(
            _levantar(httpx.ReadTimeout("read_timeout")),
            10.0,
            INCERTO,
            "transporte_incerto",
            None,
            id="read_timeout",
        ),
        pytest.param(
            _levantar(httpx.WriteTimeout("write_timeout")),
            10.0,
            INCERTO,
            "transporte_incerto",
            None,
            id="write_timeout",
        ),
        pytest.param(
            _levantar(httpx.ReadError("read_error")),
            10.0,
            INCERTO,
            "transporte_incerto",
            None,
            id="read_error",
        ),
        pytest.param(
            _levantar(httpx.WriteError("write_error")),
            10.0,
            INCERTO,
            "transporte_incerto",
            None,
            id="write_error",
        ),
        pytest.param(
            _levantar(httpx.RemoteProtocolError("protocol")),
            10.0,
            INCERTO,
            "transporte_incerto",
            None,
            id="remote_protocol_error",
        ),
        # TimeoutError do asyncio.timeout
        pytest.param(
            _handler_lento,
            0.05,
            INCERTO,
            "prazo_esgotado",
            None,
            id="asyncio_timeout",
        ),
        # 2xx aceito
        pytest.param(
            _responder(200, json_body={"messages": [{"id": "wamid.123"}]}),
            10.0,
            ACEITO,
            "aceito",
            "wamid.123",
            id="200_valido",
        ),
        pytest.param(
            _responder(201, json_body={"messages": [{"id": "a" * 512}]}),
            10.0,
            ACEITO,
            "aceito",
            "a" * 512,
            id="201_id_512_chars",
        ),
        # 2xx resposta incompleta
        pytest.param(
            _responder(200, text="nao-json"),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_nao_json",
        ),
        pytest.param(
            _responder(200, json_body={}),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_sem_messages",
        ),
        pytest.param(
            _responder(200, json_body={"messages": []}),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_messages_vazio",
        ),
        pytest.param(
            _responder(200, json_body={"messages": [{"id": ""}]}),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_id_vazio",
        ),
        pytest.param(
            _responder(200, json_body={"messages": [{"id": "wamid. com espaco"}]}),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_id_com_espaco",
        ),
        pytest.param(
            _responder(200, json_body={"messages": [{"id": "a" * 513}]}),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_id_513_chars",
        ),
        pytest.param(
            _responder(200, json_body={"messages": [{"id": "wamid.\nquebra"}]}),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_id_controle",
        ),
        pytest.param(
            _responder(200, json_body={"messages": [{"id": "wamid.é"}]}),
            10.0,
            INCERTO,
            "resposta_incompleta",
            None,
            id="200_id_nao_ascii",
        ),
        # Limite de taxa (429 ou 130429)
        pytest.param(
            _responder(429, text="Too Many Requests"),
            10.0,
            REJEICAO_TEMPORARIA,
            "limite_taxa",
            None,
            id="status_429",
        ),
        pytest.param(
            _responder(400, json_body={"error": {"code": 130429}}),
            10.0,
            REJEICAO_TEMPORARIA,
            "limite_taxa",
            None,
            id="erro_130429_em_400",
        ),
        pytest.param(
            _responder(500, json_body={"error": {"code": 130429}}),
            10.0,
            REJEICAO_TEMPORARIA,
            "limite_taxa",
            None,
            id="erro_130429_em_500",
        ),
        # Limite de par (131056)
        pytest.param(
            _responder(400, json_body={"error": {"code": 131056}}),
            10.0,
            REJEICAO_TEMPORARIA,
            "limite_par",
            None,
            id="erro_131056_em_400",
        ),
        pytest.param(
            _responder(500, json_body={"error": {"code": 131056}}),
            10.0,
            REJEICAO_TEMPORARIA,
            "limite_par",
            None,
            id="erro_131056_em_500",
        ),
        # Janela encerrada (131047)
        pytest.param(
            _responder(400, json_body={"error": {"code": 131047}}),
            10.0,
            PERMANENTE,
            "janela_encerrada",
            None,
            id="erro_131047",
        ),
        # Autenticação (190 ou 401/403)
        pytest.param(
            _responder(400, json_body={"error": {"code": 190}}),
            10.0,
            PERMANENTE,
            "autenticacao",
            None,
            id="erro_190",
        ),
        pytest.param(
            _responder(401, text="Unauthorized"),
            10.0,
            PERMANENTE,
            "autenticacao",
            None,
            id="status_401",
        ),
        pytest.param(
            _responder(403, json_body={"error": {"code": 10}}),
            10.0,
            PERMANENTE,
            "autenticacao",
            None,
            id="status_403",
        ),
        # Payload inválido (100, 131008, 131009 ou 400/404 com error bem formado)
        pytest.param(
            _responder(400, json_body={"error": {"code": 100}}),
            10.0,
            PERMANENTE,
            "payload_invalido",
            None,
            id="erro_100",
        ),
        pytest.param(
            _responder(400, json_body={"error": {"code": 131008}}),
            10.0,
            PERMANENTE,
            "payload_invalido",
            None,
            id="erro_131008",
        ),
        pytest.param(
            _responder(400, json_body={"error": {"code": 131009}}),
            10.0,
            PERMANENTE,
            "payload_invalido",
            None,
            id="erro_131009",
        ),
        pytest.param(
            _responder(400, json_body={"error": {"code": 999}}),
            10.0,
            PERMANENTE,
            "payload_invalido",
            None,
            id="status_400_com_error",
        ),
        pytest.param(
            _responder(404, json_body={"error": {"code": 803}}),
            10.0,
            PERMANENTE,
            "payload_invalido",
            None,
            id="status_404_com_error",
        ),
        # Outro 4xx com error bem formado -> rejeicao_generica
        pytest.param(
            _responder(422, json_body={"error": {"code": 999}}),
            10.0,
            PERMANENTE,
            "rejeicao_generica",
            None,
            id="status_422_com_error",
        ),
        # 3xx -> redirecionamento
        pytest.param(
            _responder(302, headers={"Location": "https://example.com/novo"}),
            10.0,
            INCERTO,
            "redirecionamento",
            None,
            id="status_302",
        ),
        # 5xx (sem 130429/131056) -> servidor_ambiguo
        pytest.param(
            _responder(500, json_body={"error": {"code": 2}}),
            10.0,
            INCERTO,
            "servidor_ambiguo",
            None,
            id="status_500_generico",
        ),
        pytest.param(
            _responder(503, headers={"Retry-After": "30"}),
            10.0,
            INCERTO,
            "servidor_ambiguo",
            None,
            id="status_503_ignora_retry_after",
        ),
        # Qualquer outra coisa -> resposta_nao_reconhecida
        pytest.param(
            _responder(400, text="<html>proxy</html>"),
            10.0,
            INCERTO,
            "resposta_nao_reconhecida",
            None,
            id="status_400_sem_error",
        ),
        pytest.param(
            _responder(404, json_body={}),
            10.0,
            INCERTO,
            "resposta_nao_reconhecida",
            None,
            id="status_404_sem_error",
        ),
        pytest.param(
            _responder(400, json_body={"error": {"code": "100"}}),
            10.0,
            INCERTO,
            "resposta_nao_reconhecida",
            None,
            id="error_code_string",
        ),
        pytest.param(
            _responder(400, json_body={"error": {"code": True}}),
            10.0,
            INCERTO,
            "resposta_nao_reconhecida",
            None,
            id="error_code_bool",
        ),
        pytest.param(
            _responder(418, text="teapot"),
            10.0,
            INCERTO,
            "resposta_nao_reconhecida",
            None,
            id="status_418_sem_error",
        ),
    ],
)
async def test_envio_classifica_desfechos(
    handler,
    prazo: float,
    desfecho_esperado: str,
    motivo_esperado: str,
    id_esperado: str | None,
):
    emissor = _emissor_com_handler(handler)
    resultado = await emissor.enviar("5511998887789", "oi", prazo_segundos=prazo)

    assert _SLUG_RE.fullmatch(resultado.motivo)
    assert resultado.desfecho == desfecho_esperado
    assert resultado.motivo == motivo_esperado
    assert resultado.id_externo == id_esperado
    assert resultado.retry_after is None


@pytest.mark.parametrize(
    ("cabecalho", "esperado"),
    [
        pytest.param("30", timedelta(seconds=30), id="inteiro_30"),
        pytest.param("0", timedelta(seconds=0), id="inteiro_0"),
        pytest.param("86400", timedelta(seconds=86400), id="inteiro_limite_86400"),
        pytest.param(
            "Mon, 15 Jun 2026 12:02:30 GMT",
            timedelta(seconds=150),
            id="data_futura_gmt",
        ),
        pytest.param(
            "Mon, 15 Jun 2026 11:55:00 GMT",
            timedelta(0),
            id="data_passada_gmt",
        ),
        pytest.param("-1", None, id="negativo"),
        pytest.param("1.5", None, id="decimal"),
        pytest.param("abc", None, id="texto"),
        pytest.param("100000", None, id="acima_de_86400"),
        pytest.param("Mon, 15 Jun 2026 12:02:30", None, id="data_sem_fuso"),
        pytest.param(
            "Mon, 15 Jun 2026 14:02:30 +0200",
            None,
            id="data_fuso_nao_utc",
        ),
        pytest.param(None, None, id="ausente"),
    ],
)
async def test_retry_after(cabecalho: str | None, esperado: timedelta | None):
    headers = {"Retry-After": cabecalho} if cabecalho is not None else None
    emissor = _emissor_com_handler(
        _responder(429, headers=headers),
        relogio=lambda: _RELOGIO_FIXO,
    )
    resultado = await emissor.enviar("5511998887789", "oi")

    assert resultado.desfecho == REJEICAO_TEMPORARIA
    assert resultado.motivo == "limite_taxa"
    assert resultado.retry_after == esperado


@pytest.mark.parametrize(
    ("codigo_erro", "motivo_esperado"),
    [
        (130429, "limite_taxa"),
        (131056, "limite_par"),
    ],
)
async def test_retry_after_em_codigos_meta(
    codigo_erro: int, motivo_esperado: str
):
    emissor = _emissor_com_handler(
        _responder(
            400,
            json_body={"error": {"code": codigo_erro}},
            headers={"Retry-After": "45"},
        )
    )
    resultado = await emissor.enviar("5511998887789", "oi")

    assert resultado == ResultadoEnvio(
        desfecho=REJEICAO_TEMPORARIA,
        motivo=motivo_esperado,
        id_externo=None,
        retry_after=timedelta(seconds=45),
    )


async def test_nao_segue_redirect():
    chamadas = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal chamadas
        chamadas += 1
        return httpx.Response(
            302, headers={"Location": "https://graph.facebook.com/outro"}
        )

    emissor = _emissor_com_handler(handler)
    resultado = await emissor.enviar("5511998887789", "oi")

    assert chamadas == 1
    assert resultado == ResultadoEnvio(INCERTO, "redirecionamento")


@pytest.mark.parametrize(
    ("efeito", "desfecho_esperado", "motivo_esperado"),
    [
        (httpx.Response(500, text="erro"), INCERTO, "servidor_ambiguo"),
        (httpx.Response(503, text="indisponivel"), INCERTO, "servidor_ambiguo"),
        (httpx.PoolTimeout("pool"), REJEICAO_TEMPORARIA, "falha_pre_envio"),
    ],
)
async def test_uma_unica_requisicao_sem_retry_interno(
    efeito, desfecho_esperado: str, motivo_esperado: str
):
    chamadas = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal chamadas
        chamadas += 1
        if isinstance(efeito, Exception):
            raise efeito
        return efeito

    emissor = _emissor_com_handler(handler)
    resultado = await emissor.enviar("5511998887789", "oi")

    assert chamadas == 1
    assert resultado.desfecho == desfecho_esperado
    assert resultado.motivo == motivo_esperado


_TEXTO_SENTINELA = "SEGREDO-TEXTO"
_TELEFONE_SENTINELA = "5511999990000"
_TOKEN_SENTINELA = "TOKEN-SEGREDO"
_TUDO_SENTINELA = f"{_TEXTO_SENTINELA} {_TELEFONE_SENTINELA} {_TOKEN_SENTINELA}"


@pytest.mark.parametrize(
    ("handler", "prazo"),
    [
        pytest.param(_levantar(httpx.PoolTimeout(_TUDO_SENTINELA)), 10.0, id="pool_timeout"),
        pytest.param(_levantar(httpx.ConnectError(_TUDO_SENTINELA)), 10.0, id="connect_error"),
        pytest.param(_levantar(httpx.ReadTimeout(_TUDO_SENTINELA)), 10.0, id="read_timeout"),
        pytest.param(_handler_lento, 0.05, id="prazo_esgotado"),
        pytest.param(_responder(200, text=_TUDO_SENTINELA), 10.0, id="resposta_incompleta"),
        pytest.param(_responder(429, text=_TUDO_SENTINELA), 10.0, id="limite_taxa"),
        pytest.param(
            _responder(400, json_body={"error": {"code": 131056, "message": _TUDO_SENTINELA}}),
            10.0,
            id="limite_par",
        ),
        pytest.param(
            _responder(400, json_body={"error": {"code": 131047, "message": _TUDO_SENTINELA}}),
            10.0,
            id="janela_encerrada",
        ),
        pytest.param(_responder(401, text=_TUDO_SENTINELA), 10.0, id="autenticacao"),
        pytest.param(
            _responder(400, json_body={"error": {"code": 100, "message": _TUDO_SENTINELA}}),
            10.0,
            id="payload_invalido",
        ),
        pytest.param(
            _responder(422, json_body={"error": {"code": 999, "message": _TUDO_SENTINELA}}),
            10.0,
            id="rejeicao_generica",
        ),
        pytest.param(
            _responder(302, headers={"Location": f"https://example.com/{_TOKEN_SENTINELA}"}),
            10.0,
            id="redirecionamento",
        ),
        pytest.param(_responder(500, text=_TUDO_SENTINELA), 10.0, id="servidor_ambiguo"),
        pytest.param(_responder(418, text=_TUDO_SENTINELA), 10.0, id="resposta_nao_reconhecida"),
    ],
)
async def test_sentinelas_nao_vazam_em_motivo_nem_logs(
    handler, prazo: float, caplog: pytest.LogCaptureFixture
):
    emissor = _emissor_com_handler(handler, token=_TOKEN_SENTINELA)
    with caplog.at_level(logging.DEBUG):
        resultado = await emissor.enviar(
            _TELEFONE_SENTINELA, _TEXTO_SENTINELA, prazo_segundos=prazo
        )

    assert resultado.desfecho != ACEITO
    for sentinela in (_TEXTO_SENTINELA, _TELEFONE_SENTINELA, _TOKEN_SENTINELA):
        assert sentinela not in resultado.motivo
        assert sentinela not in caplog.text
