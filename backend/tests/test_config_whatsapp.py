"""Configurações novas do fluxo de WhatsApp têm defaults seguros."""

from app.core.config import settings


def test_ambiente_default_dev():
    assert settings.AMBIENTE in ("dev", "test", "prod")


def test_openai_model_tem_default():
    assert settings.OPENAI_MODEL  # nunca vazio


def test_segredos_sao_strings():
    # Ausentes viram string vazia (opcionais), nunca None nem exceção.
    assert isinstance(settings.OPENAI_API_KEY, str)
    assert isinstance(settings.WHATSAPP_SIMULACAO_SECRET, str)
