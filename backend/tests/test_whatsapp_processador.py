"""Mensagem que não é texto recebe a orientação pelo caminho durável (fila,
worker e envio), sem chamar o extrator; a rota tem a própria prova em
test_whatsapp_webhook.py."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.whatsapp_emissor import EmissorFake
from app.services.whatsapp_service import MSG_SO_TEXTO
from app.whatsapp_worker import (
    EventoWhatsapp,
    admitir_lote,
    enviar_uma_vez,
    processar_uma_vez,
)

_ORIGEM = "123456"
_TEL = "5511998887789"
_MID = "wamid.processador-nao-texto"


def _extrator_proibido():
    pytest.fail("Não texto não pode chamar o extrator")


async def test_nao_texto_emite_orientacao(app_engine, admin_engine):
    fabrica = async_sessionmaker(app_engine, expire_on_commit=False)
    agora = datetime.now(timezone.utc).replace(microsecond=0)
    evento = EventoWhatsapp(_ORIGEM, _TEL, _MID, "audio", None, agora)
    async with fabrica.begin() as db:
        assert not await admitir_lote(db, [evento])

    emissor = EmissorFake()
    assert await processar_uma_vez(fabrica, _extrator_proibido)
    assert await enviar_uma_vez(fabrica, emissor, origem_configurada=_ORIGEM)

    assert emissor.enviados == [(_TEL, MSG_SO_TEXTO)]
    async with admin_engine.connect() as db:
        estados = (await db.execute(text(
            "SELECT i.estado AS inbox, o.estado AS outbox "
            "FROM whatsapp_inbox i JOIN whatsapp_outbox o ON o.inbox_id = i.id "
            "WHERE i.message_id = :id"
        ), {"id": _MID})).one()
    assert (estados.inbox, estados.outbox) == ("concluida", "aceita")
