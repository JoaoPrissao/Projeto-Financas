"""Os models novos estão registrados em Base.metadata com os tablenames certos."""

from app.core.database import Base


def test_models_registrados():
    tabelas = set(Base.metadata.tables.keys())
    assert {"canais_whatsapp", "codigos_pareamento", "conversas_bot"} <= tabelas


def test_import_dos_models():
    from app.models import CanalWhatsapp, CodigoPareamento, ConversaBot

    assert CanalWhatsapp.__tablename__ == "canais_whatsapp"
    assert CodigoPareamento.__tablename__ == "codigos_pareamento"
    assert ConversaBot.__tablename__ == "conversas_bot"
