"""A função de deduplicação faz o claim atômico do message_id."""

import pytest_asyncio
from sqlalchemy import text


async def _registrar(engine, message_id: str) -> bool:
    async with engine.begin() as c:
        return (
            await c.execute(
                text("SELECT whatsapp_registrar_mensagem(:m)"),
                {"m": message_id},
            )
        ).scalar()


async def test_primeiro_registro_retorna_true(app_engine):
    assert await _registrar(app_engine, "wamid.AAA") is True


async def test_registro_repetido_retorna_false(app_engine):
    assert await _registrar(app_engine, "wamid.BBB") is True
    assert await _registrar(app_engine, "wamid.BBB") is False
