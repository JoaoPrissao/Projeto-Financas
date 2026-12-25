"""Contrato do Extrator, exercitado pelo ExtratorFake (determinístico)."""

from datetime import date

from app.services.whatsapp_extrator import (
    ContextoExtracao,
    ExtratorFake,
)

_CTX = ContextoExtracao(
    categorias=[{"nome": "Alimentação", "tipo": "despesa"}],
    conta_padrao="Carteira",
    hoje=date(2026, 7, 16),
)


async def test_fake_reconhece_despesa():
    r = await ExtratorFake().extrair("gastei 50 no mercado", _CTX)
    assert r.entendeu
    assert r.intencao.tipo == "despesa"
    assert r.intencao.valor == "50.00"
    assert r.intencao.data == "2026-07-16"


async def test_fake_reconhece_receita_com_virgula():
    r = await ExtratorFake().extrair("recebi 1234,50 de salário", _CTX)
    assert r.entendeu
    assert r.intencao.tipo == "receita"
    assert r.intencao.valor == "1234.50"


async def test_fake_nao_entende_conversa_solta():
    r = await ExtratorFake().extrair("oi, tudo bem?", _CTX)
    assert not r.entendeu
    assert r.intencao is None


async def test_extrator_worker_diferencia_falha_e_nao_entendimento(monkeypatch):
    from types import SimpleNamespace

    import httpx
    import openai
    import pytest

    from app.core.config import settings
    from app.services import whatsapp_extrator

    classe_erro = getattr(whatsapp_extrator, "ErroExtracao", None)
    assert classe_erro is not None, "O worker precisa distinguir falha de resposta legítima"

    request = httpx.Request("POST", "https://example.test/")
    respostas = [
        openai.APIConnectionError(request=request),
        openai.APIStatusError("limite", response=httpx.Response(429, request=request), body=None),
        openai.APIStatusError("denied", response=httpx.Response(401, request=request), body=None),
        SimpleNamespace(choices=[]),
        SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            parsed=whatsapp_extrator._SaidaLLM(entendeu=False),
        ))]),
        openai.APIConnectionError(request=request),
    ]
    configuracoes = []

    async def parse(**_):
        proxima = respostas.pop(0)
        if isinstance(proxima, Exception):
            raise proxima
        return proxima

    def cliente_fake(**kwargs):
        configuracoes.append(kwargs)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))

    monkeypatch.setattr(openai, "AsyncOpenAI", cliente_fake)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "")
    with pytest.raises(classe_erro) as sem_chave:
        whatsapp_extrator.get_extrator_worker()
    assert sem_chave.value.codigo == "extrator_configuracao"
    assert not sem_chave.value.transitorio and not configuracoes

    worker = whatsapp_extrator.ExtratorOpenAI("test-key", "fake-model", modo_worker=True)
    assert configuracoes[-1]["max_retries"] == 0
    for transitorio in (True, True, False, False):
        with pytest.raises(classe_erro) as falha:
            await worker.extrair("teste", _CTX)
        assert falha.value.transitorio is transitorio
    legitimo = await worker.extrair("teste", _CTX)
    assert legitimo.entendeu is False and legitimo.intencao is None
    simulacao = whatsapp_extrator.ExtratorOpenAI("test-key", "fake-model")
    assert (await simulacao.extrair("teste", _CTX)).entendeu is False


async def test_extrator_fake_devolve_conta_mencionada():
    r = await ExtratorFake(conta="Nubank", categoria="Alimentação").extrair(
        "gastei 50 no mercado no nubank", _CTX
    )
    assert r.intencao.conta == "Nubank"
    assert r.intencao.categoria == "Alimentação"
    # sem configuração, o contrato antigo permanece: conta nula
    assert (await ExtratorFake().extrair("gastei 50", _CTX)).intencao.conta is None


def test_contexto_sem_contas_tem_padrao_vazio():
    assert _CTX.contas == []


def test_prompt_lista_contas_ativas_so_quando_existem():
    from dataclasses import replace

    from app.services import whatsapp_extrator

    assert "Contas ativas" not in whatsapp_extrator._prompt_sistema(_CTX)

    com = whatsapp_extrator._prompt_sistema(
        replace(_CTX, contas=[{"nome": "Nubank"}, {"nome": "Itaú"}])
    )
    assert "Contas ativas: Nubank, Itaú" in com
    assert "conta=null" in com


async def test_extrator_openai_schema_inclui_conta(monkeypatch):
    from types import SimpleNamespace

    import openai

    from app.services import whatsapp_extrator

    assert "conta" in whatsapp_extrator._SaidaLLM.model_fields

    async def parse(**_):
        parsed = whatsapp_extrator._SaidaLLM(
            entendeu=True, tipo="despesa", valor=50, descricao="mercado",
            conta="  Nubank ",
        )
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))]
        )

    monkeypatch.setattr(
        openai,
        "AsyncOpenAI",
        lambda **_: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))
        ),
    )
    r = await whatsapp_extrator.ExtratorOpenAI("test-key", "fake-model").extrair(
        "gastei 50 no mercado no nubank", _CTX
    )
    assert r.intencao.conta == "Nubank"
