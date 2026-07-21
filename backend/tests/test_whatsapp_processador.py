"""O processador em background emite orientação para não-texto sem tocar o
cérebro; o caminho de texto é coberto na integração do webhook (Task 7)."""

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.whatsapp_emissor import EmissorFake
from app.services.whatsapp_extrator import ExtratorFake
from app.services.whatsapp_service import MSG_SO_TEXTO, processar_webhook


async def test_nao_texto_emite_orientacao(app_engine):
    session_factory = async_sessionmaker(app_engine, expire_on_commit=False)
    emissor = EmissorFake()

    await processar_webhook(
        session_factory,
        lambda: ExtratorFake(),
        emissor,
        telefone="5511998887789",
        tipo="audio",
        texto=None,
    )

    assert emissor.enviados == [("5511998887789", MSG_SO_TEXTO)]
