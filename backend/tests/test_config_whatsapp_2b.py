"""Testes de defaults, injeção e validação fail-fast das configs WHATSAPP_2B."""

import os

import pytest

from app.core.config import (
    JANELA_TEXTO_META_SEGUNDOS,
    RETENCAO_MINIMA_SEGUNDOS,
    WHATSAPP_2B_PADROES,
    Settings,
)


def _preparar_env_limpo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante variáveis obrigatórias e remove qualquer WHATSAPP_2B_* herdada."""
    monkeypatch.setenv(
        "DATABASE_URL",
        os.getenv("DATABASE_URL") or "postgresql+asyncpg://u:p@localhost:5432/db",
    )
    monkeypatch.setenv(
        "SECRET_KEY",
        os.getenv("SECRET_KEY") or "segredo-de-teste",
    )
    for nome in WHATSAPP_2B_PADROES:
        monkeypatch.delenv(nome, raising=False)


def test_config_2b_padroes_validos(monkeypatch):
    _preparar_env_limpo(monkeypatch)
    cfg = Settings()

    for nome, padrao in WHATSAPP_2B_PADROES.items():
        valor = getattr(cfg, nome)
        assert type(valor) is int
        assert valor == padrao

    assert cfg.WHATSAPP_2B_MAX_CORPO_BYTES == 3_000_000
    assert cfg.WHATSAPP_2B_MAX_CANDIDATOS == 100


def test_config_2b_valores_injetaveis(monkeypatch):
    _preparar_env_limpo(monkeypatch)
    monkeypatch.setenv("WHATSAPP_2B_COTA_POR_JANELA", "3")
    monkeypatch.setenv("WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS", "0")

    cfg = Settings()

    assert type(cfg.WHATSAPP_2B_COTA_POR_JANELA) is int
    assert cfg.WHATSAPP_2B_COTA_POR_JANELA == 3
    assert type(cfg.WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS) is int
    assert cfg.WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS == 0


@pytest.mark.parametrize(
    ("variaveis", "trecho"),
    [
        # Valor nao inteiro
        (
            {"WHATSAPP_2B_COTA_POR_JANELA": "abc"},
            "deve ser um inteiro",
        ),
        # Zero e negativo em campo de minimo 1
        (
            {"WHATSAPP_2B_MAX_CANDIDATOS": "0"},
            "WHATSAPP_2B_MAX_CANDIDATOS deve ser >= 1",
        ),
        (
            {"WHATSAPP_2B_MAX_CANDIDATOS": "-5"},
            "WHATSAPP_2B_MAX_CANDIDATOS deve ser >= 1",
        ),
        # Negativo no unico campo com minimo 0
        (
            {"WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS": "-1"},
            "WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS deve ser >= 0",
        ),
        # ATIVOS_POR_REMETENTE > ATIVOS_GLOBAIS (default global = 1000)
        (
            {"WHATSAPP_2B_ATIVOS_POR_REMETENTE": "1001"},
            "ATIVOS_POR_REMETENTE",
        ),
        # MARCAS_POR_REMETENTE > MARCAS_GLOBAIS (default global = 100_000)
        (
            {"WHATSAPP_2B_MARCAS_POR_REMETENTE": "100001"},
            "MARCAS_POR_REMETENTE",
        ),
        # LEASE_SEGUNDOS <= TIMEOUT_EXTRACAO_SEGUNDOS (default timeout = 15)
        (
            {"WHATSAPP_2B_LEASE_SEGUNDOS": "15"},
            "LEASE_SEGUNDOS",
        ),
        (
            {"WHATSAPP_2B_LEASE_SEGUNDOS": "10"},
            "LEASE_SEGUNDOS",
        ),
        # ENVIO_LEASE_SEGUNDOS <= ENVIO_PRAZO_HTTP_SEGUNDOS (10) + ENVIO_ESPERA_LOCKS_SEGUNDOS (5)
        (
            {"WHATSAPP_2B_ENVIO_LEASE_SEGUNDOS": "15"},
            "ENVIO_LEASE_SEGUNDOS",
        ),
        (
            {"WHATSAPP_2B_ENVIO_LEASE_SEGUNDOS": "14"},
            "ENVIO_LEASE_SEGUNDOS",
        ),
        # PRAZO_SEGUNDOS > 24 h
        (
            {"WHATSAPP_2B_PRAZO_SEGUNDOS": str(JANELA_TEXTO_META_SEGUNDOS + 1)},
            "PRAZO_SEGUNDOS",
        ),
        # RETENCAO_SEGUNDOS < 8 dias (com IDADE_MAXIMA reduzida p/ nao violar a regra idade + 24h)
        (
            {
                "WHATSAPP_2B_RETENCAO_SEGUNDOS": str(RETENCAO_MINIMA_SEGUNDOS - 1),
                "WHATSAPP_2B_IDADE_MAXIMA_SEGUNDOS": str(6 * 24 * 60 * 60),
            },
            "pelo menos 8 dias",
        ),
        # RETENCAO_SEGUNDOS (8 d) < IDADE_MAXIMA_SEGUNDOS + 24 h (sem violar minimo de 8 d)
        (
            {
                "WHATSAPP_2B_IDADE_MAXIMA_SEGUNDOS": str(7 * 24 * 60 * 60 + 1),
            },
            "IDADE_MAXIMA_SEGUNDOS mais 24 h",
        ),
        # BACKOFF_BASE_SEGUNDOS > BACKOFF_MAX_SEGUNDOS (default max = 300)
        (
            {"WHATSAPP_2B_BACKOFF_BASE_SEGUNDOS": "301"},
            "BACKOFF_BASE",
        ),
        # ENVIO_BACKOFF_BASE_SEGUNDOS > ENVIO_BACKOFF_MAX_SEGUNDOS (default max = 300)
        (
            {"WHATSAPP_2B_ENVIO_BACKOFF_BASE_SEGUNDOS": "301"},
            "BACKOFF_BASE",
        ),
    ],
)
def test_config_2b_invalidos_levantam_runtime_error(
    monkeypatch, variaveis, trecho
):
    _preparar_env_limpo(monkeypatch)
    for chave, valor in variaveis.items():
        monkeypatch.setenv(chave, valor)

    with pytest.raises(RuntimeError) as exc_info:
        Settings()

    if trecho:
        assert trecho in str(exc_info.value)
