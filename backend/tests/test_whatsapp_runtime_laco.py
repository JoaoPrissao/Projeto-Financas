"""Laço supervisionado do worker 2b, com unidades falsas e sem banco."""

from __future__ import annotations

import asyncio
import logging

import pytest

from app.whatsapp_runtime import (
    ContratoSchemaIncompativel,
    PoliticaRuntime,
    executar_worker,
)
from app.whatsapp_worker import politicas_de_settings

LOGGER = "app.whatsapp_runtime"


def instalar(monkeypatch, *, contrato=None, processar=None, enviar=None, limpar=None):
    """Troca as unidades por corrotinas falsas; devolve a lista ordenada de eventos."""
    eventos: list = []

    async def _contrato(fabrica):
        if contrato is not None:
            await contrato()

    async def _processar(fabrica, criar_extrator, **kw):
        eventos.append("processar")
        return await processar() if processar else False

    async def _enviar(fabrica, emissor, **kw):
        eventos.append("enviar")
        return await enviar() if enviar else False

    async def _limpar(fabrica, **kw):
        eventos.append(("limpar", kw.get("limite")))
        return await limpar() if limpar else 0

    monkeypatch.setattr("app.whatsapp_runtime.verificar_contrato_schema", _contrato)
    monkeypatch.setattr("app.whatsapp_runtime.processar_uma_vez", _processar)
    monkeypatch.setattr("app.whatsapp_runtime.enviar_uma_vez", _enviar)
    monkeypatch.setattr("app.whatsapp_runtime.limpar_marcas_uma_vez", _limpar)
    return eventos


def esperar_falso(eventos, depois=None):
    """Registra a espera, cede o controle e deixa o teste reagir a ela."""

    async def _esperar(segundos):
        eventos.append(("espera", segundos))
        await asyncio.sleep(0)
        if depois is not None:
            depois(segundos)

    return _esperar


async def rodar(parar, *, esperar=None, **politica):
    async with asyncio.timeout(5):
        await executar_worker(
            None,
            criar_extrator=lambda: None,
            emissor=object(),
            politicas=politicas_de_settings(),
            parar=parar,
            politica_runtime=PoliticaRuntime(**politica),
            esperar=esperar,
        )


def esperas_de_trabalhador(eventos):
    # A manutenção espera 60 s entre os lotes; o resto é do trabalhador.
    return [e[1] for e in eventos if isinstance(e, tuple) and e[0] == "espera" and e[1] != 60.0]


async def test_whatsapp_runtime_recusa_contrato_antes_do_claim(monkeypatch):
    async def contrato():
        raise ContratoSchemaIncompativel(["funcao:x"])

    eventos = instalar(monkeypatch, contrato=contrato)
    parar = asyncio.Event()

    with pytest.raises(ContratoSchemaIncompativel) as exc:
        await rodar(parar, esperar=esperar_falso(eventos))

    assert exc.value.faltando == ("funcao:x",)
    assert eventos == []


async def test_whatsapp_runtime_poll_quando_fila_vazia(monkeypatch):
    eventos = instalar(monkeypatch)
    parar = asyncio.Event()

    def depois(_):
        if esperas_de_trabalhador(eventos).count(1.0) >= 4:
            parar.set()

    await rodar(parar, esperar=esperar_falso(eventos, depois))

    assert set(esperas_de_trabalhador(eventos)) == {1.0}
    assert eventos.count("processar") >= 2  # os dois trabalhadores


async def test_whatsapp_runtime_trabalho_sem_espera(monkeypatch):
    resultados = iter([True, True, True])

    async def processar():
        return next(resultados, False)

    eventos = instalar(monkeypatch, processar=processar)
    parar = asyncio.Event()

    def depois(segundos):
        if segundos == 1.0:
            parar.set()

    await rodar(parar, esperar=esperar_falso(eventos, depois), trabalhadores=1)

    relevantes = [e for e in eventos if e == "processar" or e == ("espera", 1.0)]
    assert relevantes == ["processar"] * 4 + [("espera", 1.0)]


async def test_whatsapp_runtime_backoff_exponencial_com_teto_e_reset(
    monkeypatch, caplog
):
    monkeypatch.setattr(logging.getLogger(LOGGER), "disabled", False)
    caplog.set_level(logging.WARNING, logger=LOGGER)
    chamadas = 0

    async def processar():
        nonlocal chamadas
        chamadas += 1
        if chamadas <= 7 or chamadas == 9:
            raise OSError("postgresql://u:senha@h/db")
        return False

    eventos = instalar(monkeypatch, processar=processar)
    parar = asyncio.Event()

    def depois(_):
        if len(esperas_de_trabalhador(eventos)) >= 9:
            parar.set()

    await rodar(parar, esperar=esperar_falso(eventos, depois), trabalhadores=1)

    assert esperas_de_trabalhador(eventos) == [1, 2, 4, 8, 16, 30, 30, 1.0, 1]
    linhas = [r.getMessage() for r in caplog.records if r.name == LOGGER]
    assert len(linhas) == 8
    assert all("worker_indisponivel tipo=OSError" in linha for linha in linhas)
    assert "senha" not in caplog.text
    assert "postgresql" not in caplog.text


async def test_whatsapp_runtime_parada_interrompe_novos_claims(monkeypatch):
    parar = asyncio.Event()

    async def processar():
        parar.set()
        return True

    eventos = instalar(monkeypatch, processar=processar)

    await rodar(parar, esperar=esperar_falso(eventos), trabalhadores=1)

    assert eventos.count("processar") == 1
    assert eventos.count("enviar") == 0


async def test_whatsapp_runtime_dreno_cancela_o_que_nao_termina(monkeypatch):
    iniciou = asyncio.Event()

    async def processar():
        iniciou.set()
        await asyncio.Event().wait()

    instalar(monkeypatch, processar=processar)
    parar = asyncio.Event()
    antes = set(asyncio.all_tasks())

    async with asyncio.timeout(5):
        tarefa = asyncio.create_task(
            executar_worker(
                None,
                criar_extrator=lambda: None,
                emissor=object(),
                politicas=politicas_de_settings(),
                parar=parar,
                politica_runtime=PoliticaRuntime(trabalhadores=1, dreno_segundos=0.2),
            )
        )
        await iniciou.wait()
        parar.set()
        await asyncio.wait_for(tarefa, timeout=2)

    assert set(asyncio.all_tasks()) == antes


async def test_whatsapp_runtime_manutencao_periodica_em_lotes(monkeypatch):
    parar = asyncio.Event()

    async def limpar():
        if sum(1 for e in eventos if isinstance(e, tuple) and e[0] == "limpar") >= 3:
            parar.set()
        return 0

    eventos = instalar(monkeypatch, limpar=limpar)

    await rodar(parar, esperar=esperar_falso(eventos), trabalhadores=1)

    lotes = [e[1] for e in eventos if isinstance(e, tuple) and e[0] == "limpar"]
    assert len(lotes) >= 2
    assert set(lotes) == {500}


async def test_whatsapp_runtime_dois_trabalhadores_por_padrao(monkeypatch):
    padrao = PoliticaRuntime()
    assert padrao.trabalhadores == 2
    assert padrao.poll_segundos == 1.0
    assert padrao.backoff_max_segundos == 30.0
    assert padrao.manutencao_segundos == 60.0
    assert padrao.manutencao_lote == 500
    assert padrao.dreno_segundos == 20.0

    parar = asyncio.Event()
    barreira = asyncio.Barrier(2)

    async def processar():
        await barreira.wait()  # só passa se os dois trabalhadores chegam juntos
        parar.set()
        return False

    eventos = instalar(monkeypatch, processar=processar)

    await rodar(parar, esperar=esperar_falso(eventos))

    assert eventos.count("processar") == 2


async def test_whatsapp_runtime_erro_inesperado_encerra_as_demais_e_relanca(
    monkeypatch,
):
    instalar(monkeypatch)
    parar = asyncio.Event()
    antes = set(asyncio.all_tasks())

    async def esperar_quebrado(segundos):
        raise RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        await rodar(parar, esperar=esperar_quebrado)

    assert parar.is_set()
    assert set(asyncio.all_tasks()) == antes
