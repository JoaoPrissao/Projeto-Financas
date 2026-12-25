"""Helpers puros do domínio da conversa do bot."""

import uuid

from app.services.whatsapp_dominio import (
    classificar_confirmacao,
    derivar_sentido,
    extrair_codigo,
    mapear_categoria,
    normaliza_telefone,
    resolver_nome,
    resumo_intencao,
)

_CONTAS = [
    {"id": 1, "nome": "Nubank"},
    {"id": 2, "nome": "Nubank PJ"},
    {"id": 3, "nome": "Itaú Corrente"},
    {"id": 4, "nome": "Itaú Poupança"},
]


def test_resolver_nome_exata_vence_parcial():
    r = resolver_nome("nubank", _CONTAS)
    assert r.status == "unica"
    assert r.escolhido["id"] == 1


def test_resolver_nome_sem_acento_e_caixa():
    r = resolver_nome("  ITAU   corrente ", _CONTAS)
    assert r.status == "unica"
    assert r.escolhido["id"] == 3


def test_resolver_nome_parcial_unica():
    r = resolver_nome("pj", _CONTAS)
    assert r.status == "unica"
    assert r.escolhido["id"] == 2
    # palavras em qualquer ordem
    assert resolver_nome("poupanca itau", _CONTAS).escolhido["id"] == 4


def test_resolver_nome_ambigua_lista_opcoes():
    r = resolver_nome("itau", _CONTAS)
    assert r.status == "ambigua"
    assert r.escolhido is None
    assert [o["id"] for o in r.opcoes] == [3, 4]


def test_resolver_nome_ausente():
    assert resolver_nome("bradesco", _CONTAS).status == "ausente"
    # palavra solta de outro nome não casa por prefixo
    assert resolver_nome("nub", _CONTAS).status == "ausente"
    assert resolver_nome("nubank", []).status == "ausente"


def test_resolver_nome_vazio_e_none_sao_ausentes():
    assert resolver_nome(None, _CONTAS).status == "ausente"
    assert resolver_nome("", _CONTAS).status == "ausente"
    assert resolver_nome("   ", _CONTAS).status == "ausente"
    assert resolver_nome("!!!", _CONTAS).status == "ausente"


def test_resolver_nome_duplicata_exata_e_ambigua():
    dup = [{"id": 1, "nome": "Carteira"}, {"id": 2, "nome": "carteira"}]
    assert resolver_nome("Carteira", dup).status == "ambigua"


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
    assert "conta" not in r  # pendência antiga: formato inalterado


def test_resumo_intencao_mostra_conta_e_categoria_resolvidas():
    base = {"tipo": "despesa", "valor": "50.00", "descricao": "mercado", "data": "2026-07-16"}
    com = resumo_intencao({**base, "conta_nome": "Nubank", "categoria_nome": "Alimentação"})
    assert "conta Nubank" in com and "Alimentação" in com
    sem = resumo_intencao({**base, "conta_nome": "Nubank", "categoria_nome": None})
    assert "sem categoria" in sem
