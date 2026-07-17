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
