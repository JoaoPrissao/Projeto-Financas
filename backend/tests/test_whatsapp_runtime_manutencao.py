"""A manutenção do worker 2b usa retenção, lote e janela da configuração."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from types import SimpleNamespace

from app.core.config import settings
from app.whatsapp_runtime import (
    PoliticaRuntime,
    executar_processo,
    executar_worker,
    politica_runtime_de_settings,
)
from app.whatsapp_worker import politicas_de_settings

# Valores distintos dos padrões, para a prova não passar por coincidência.
LOTE, RETENCAO, JANELA = 77, 1_000_000, 90


def test_politica_runtime_le_limpeza_da_configuracao():
    cfg = SimpleNamespace(
        WHATSAPP_2B_LIMPEZA_LIMITE=LOTE,
        WHATSAPP_2B_RETENCAO_SEGUNDOS=RETENCAO,
        WHATSAPP_2B_JANELA_SEGUNDOS=JANELA,
    )

    politica = politica_runtime_de_settings(cfg)

    assert (politica.manutencao_lote, politica.retencao_segundos, politica.janela_segundos) == (
        LOTE, RETENCAO, JANELA,
    )
    padrao = PoliticaRuntime()
    assert replace(
        politica,
        manutencao_lote=padrao.manutencao_lote,
        retencao_segundos=padrao.retencao_segundos,
        janela_segundos=padrao.janela_segundos,
    ) == padrao


async def test_manutencao_repassa_retencao_lote_e_janela(monkeypatch):
    parar = asyncio.Event()
    chamadas: list[dict] = []

    async def contrato(fabrica):
        return None

    async def nada(*args, **kwargs):
        return False

    async def limpar(fabrica, **kwargs):
        chamadas.append(kwargs)
        parar.set()
        return 0

    async def esperar(segundos):
        await asyncio.sleep(0)

    monkeypatch.setattr("app.whatsapp_runtime.verificar_contrato_schema", contrato)
    monkeypatch.setattr("app.whatsapp_runtime.processar_uma_vez", nada)
    monkeypatch.setattr("app.whatsapp_runtime.enviar_uma_vez", nada)
    monkeypatch.setattr("app.whatsapp_runtime.limpar_marcas_uma_vez", limpar)

    async with asyncio.timeout(5):
        await executar_worker(
            None,
            criar_extrator=lambda: None,
            emissor=object(),
            politicas=politicas_de_settings(),
            parar=parar,
            politica_runtime=PoliticaRuntime(
                trabalhadores=1,
                manutencao_lote=LOTE,
                retencao_segundos=RETENCAO,
                janela_segundos=JANELA,
            ),
            esperar=esperar,
        )

    assert len(chamadas) == 1
    kwargs = chamadas[0]
    assert (kwargs["limite"], kwargs["idade_segundos"], kwargs["janela_segundos"]) == (
        LOTE, RETENCAO, JANELA,
    )


async def test_executar_processo_usa_politica_da_configuracao(monkeypatch):
    recebido: dict = {}

    async def worker_falso(fabrica, **kwargs):
        recebido.update(kwargs)

    class EngineFalso:
        async def dispose(self):
            return None

    monkeypatch.setattr("app.whatsapp_runtime.get_emissor", lambda: object())
    monkeypatch.setattr("app.whatsapp_runtime.executar_worker", worker_falso)
    monkeypatch.setattr("app.whatsapp_runtime.engine", EngineFalso())
    monkeypatch.setattr(settings, "WHATSAPP_2B_LIMPEZA_LIMITE", LOTE)
    monkeypatch.setattr(settings, "WHATSAPP_2B_RETENCAO_SEGUNDOS", RETENCAO)
    monkeypatch.setattr(settings, "WHATSAPP_2B_JANELA_SEGUNDOS", JANELA)

    codigo = await executar_processo(asyncio.Event())

    assert codigo == 0
    politica = recebido["politica_runtime"]
    assert (politica.manutencao_lote, politica.retencao_segundos, politica.janela_segundos) == (
        LOTE, RETENCAO, JANELA,
    )
