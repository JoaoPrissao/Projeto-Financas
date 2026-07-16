"""Helpers puros do domínio da conversa do bot."""

import uuid

from app.services.whatsapp_dominio import (
    classificar_confirmacao,
    derivar_sentido,
    extrair_codigo,
    mapear_categoria,
    normaliza_telefone,
    resumo_intencao,
)


def test_normaliza_telefone_tira_tudo_menos_digito():
    assert normaliza_telefone("+55 (11) 99999-0000") == "5511999990000"


def test_classificar_confirmacao():
    assert classificar_confirmacao("Sim") == "sim"
    assert classificar_confirmacao("ok, pode") == "sim"
    assert classificar_confirmacao("não") == "nao"
    assert classificar_confirmacao("cancela") == "nao"
    assert classificar_confirmacao("na verdade foi 60") == "outra"


def test_derivar_sentido():
    assert derivar_sentido("despesa") == "saida"
    assert derivar_sentido("receita") == "entrada"


def test_mapear_categoria_casa_sem_acento_e_caixa():
    cid = uuid.uuid4()
    cats = [
        {"id": cid, "nome": "Alimentação", "tipo": "despesa"},
        {"id": uuid.uuid4(), "nome": "Salário", "tipo": "receita"},
    ]
    assert mapear_categoria("alimentacao", "despesa", cats) == cid
    assert mapear_categoria("Alimentação", "despesa", cats) == cid


def test_mapear_categoria_sem_correspondencia_retorna_none():
    cats = [{"id": uuid.uuid4(), "nome": "Lazer", "tipo": "despesa"}]
    assert mapear_categoria("Viagem", "despesa", cats) is None
    assert mapear_categoria(None, "despesa", cats) is None
    # nome existe mas em tipo diferente -> não casa
    assert mapear_categoria("Lazer", "receita", cats) is None


def test_extrair_codigo():
    assert extrair_codigo("123456") == "123456"
    assert extrair_codigo("meu código é 654321 ok") == "654321"
    assert extrair_codigo("gastei 50") is None  # menos de 6 dígitos


def test_resumo_intencao():
    r = resumo_intencao(
        {"tipo": "despesa", "valor": "50.00", "descricao": "mercado", "data": "2026-07-16"}
    )
    assert "50.00" in r and "mercado" in r
