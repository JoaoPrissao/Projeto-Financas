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


def test_defaults_do_webhook_meta():
    # APP_SECRET, VERIFY_TOKEN e PHONE_NUMBER_ID são fixados pelo conftest (a
    # suíte do webhook assina/verifica e monta payloads com eles); TOKEN não é
    # setado, então exerce o default vazio do Settings, e API_VERSION o "v22.0".
    assert settings.WHATSAPP_APP_SECRET == "test-app-secret"
    assert settings.WHATSAPP_VERIFY_TOKEN == "test-verify-token"
    assert settings.WHATSAPP_TOKEN == ""
    assert settings.WHATSAPP_PHONE_NUMBER_ID == "123456"
    assert settings.WHATSAPP_API_VERSION == "v22.0"
