"""Testes da verificação de contrato de schema 2b do worker do WhatsApp."""

from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.whatsapp_runtime import (
    ContratoSchemaIncompativel,
    verificar_contrato_schema,
)


@asynccontextmanager
async def _fabrica_async_migracao(app):
    url = app.url.set(drivername="postgresql+asyncpg").render_as_string(
        hide_password=False
    )
    eng = create_async_engine(url)
    try:
        yield async_sessionmaker(eng)
    finally:
        await eng.dispose()


async def test_whatsapp_contrato_schema_compativel(app_engine):
    await verificar_contrato_schema(async_sessionmaker(app_engine))


async def test_whatsapp_contrato_schema_legado_recusado(banco_migracao):
    _, app, migrar = banco_migracao
    migrar("f7a3c9e1b2d5")

    async with _fabrica_async_migracao(app) as fabrica:
        with pytest.raises(ContratoSchemaIncompativel) as exc_info:
            await verificar_contrato_schema(fabrica)

    erro = exc_info.value
    assert erro.faltando
    assert "funcao:whatsapp_claim_inbox" in erro.faltando
    assert "tabela:whatsapp_inbox" in erro.faltando
    mensagem = str(erro).lower()
    assert "password" not in mensagem
    assert "postgresql" not in mensagem
    assert "@" not in mensagem


async def test_whatsapp_contrato_schema_funcao_removida(banco_migracao):
    admin, app, migrar = banco_migracao
    migrar("head")
    with admin.begin() as db:
        db.execute(text("DROP FUNCTION public.whatsapp_envio_resolvido(uuid, uuid)"))

    async with _fabrica_async_migracao(app) as fabrica:
        with pytest.raises(ContratoSchemaIncompativel) as exc_info:
            await verificar_contrato_schema(fabrica)

    assert exc_info.value.faltando == ("funcao:whatsapp_envio_resolvido",)


async def test_whatsapp_contrato_schema_sem_permissao(banco_migracao):
    admin, app, migrar = banco_migracao
    migrar("head")
    with admin.begin() as db:
        db.execute(
            text(
                "REVOKE EXECUTE ON FUNCTION "
                "public.whatsapp_claim_inbox(timestamptz, integer, integer) "
                "FROM financas_app, PUBLIC"
            )
        )

    async with _fabrica_async_migracao(app) as fabrica:
        with pytest.raises(ContratoSchemaIncompativel) as exc_info:
            await verificar_contrato_schema(fabrica)

    assert exc_info.value.faltando == ("funcao:whatsapp_claim_inbox",)
