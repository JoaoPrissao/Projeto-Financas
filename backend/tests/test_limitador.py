"""Testes unitários do limitador de janela fixa em memória (SEG-01)."""

from fastapi import HTTPException

from app.core.limitador import LimitadorJanela, erro_429


def _limitador(agora, limite=3, janela=60, max_chaves=10_000):
    return LimitadorJanela(
        limite=limite,
        janela_segundos=janela,
        max_chaves=max_chaves,
        relogio=lambda: agora[0],
    )


def test_libera_ate_o_limite_e_bloqueia():
    agora = [0.0]
    lim = _limitador(agora)
    for _ in range(3):
        assert lim.bloqueado("a") == 0
        lim.registrar("a")
    assert lim.bloqueado("a") == 60
    agora[0] = 29.5
    assert lim.bloqueado("a") == 31


def test_janela_expira_e_reconta():
    agora = [0.0]
    lim = _limitador(agora)
    for _ in range(3):
        lim.registrar("a")
    assert lim.bloqueado("a") > 0
    agora[0] = 60.0
    assert lim.bloqueado("a") == 0
    lim.registrar("a")
    assert lim.bloqueado("a") == 0
    lim.registrar("a")
    lim.registrar("a")
    assert lim.bloqueado("a") > 0


def test_zerar_libera_so_a_chave():
    agora = [0.0]
    lim = _limitador(agora)
    for _ in range(3):
        lim.registrar("a")
        lim.registrar("b")
    lim.zerar("a")
    assert lim.bloqueado("a") == 0
    assert lim.bloqueado("b") > 0
    lim.zerar("inexistente")


def test_teto_remove_expiradas_primeiro():
    agora = [0.0]
    lim = _limitador(agora, max_chaves=3)
    lim.registrar("velha1")
    lim.registrar("velha2")
    agora[0] = 100.0
    lim.registrar("viva")
    assert len(lim) == 3
    lim.registrar("nova")
    assert len(lim) == 2
    agora[0] = 101.0
    # "viva" continua contando: a janela dela ainda não acabou.
    lim.registrar("viva")
    lim.registrar("viva")
    assert lim.bloqueado("viva") > 0


def test_teto_remove_a_mais_antiga():
    agora = [0.0]
    lim = _limitador(agora, limite=1, max_chaves=3)
    lim.registrar("k1")
    agora[0] = 1.0
    lim.registrar("k2")
    agora[0] = 2.0
    lim.registrar("k3")
    agora[0] = 3.0
    lim.registrar("k4")
    assert len(lim) == 3
    assert lim.bloqueado("k1") == 0
    assert lim.bloqueado("k2") > 0
    assert lim.bloqueado("k4") > 0


def test_limpar_zera_tudo():
    agora = [0.0]
    lim = _limitador(agora, limite=1)
    lim.registrar("a")
    lim.registrar("b")
    lim.limpar()
    assert len(lim) == 0
    assert lim.bloqueado("a") == 0


def test_erro_429_tem_retry_after_e_detail():
    erro = erro_429(42, "Muitas tentativas.")
    assert isinstance(erro, HTTPException)
    assert erro.status_code == 429
    assert erro.detail == "Muitas tentativas."
    assert erro.headers == {"Retry-After": "42"}
