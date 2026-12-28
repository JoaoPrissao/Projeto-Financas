"""Testes do handler durável do webhook WhatsApp (2b)."""

import hashlib
import hmac
import inspect
import json
from datetime import datetime, timezone

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import whatsapp_webhook
from app.core.config import settings
from app.core.database import get_db
from app.whatsapp_metricas import metricas


def assinar(raw: bytes) -> str:
    digest = hmac.new(
        settings.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256
    ).hexdigest()
    return f"sha256={digest}"


def payload_msg(
    message_id,
    telefone="5511998899001",
    *,
    tipo="text",
    texto="sim",
    origem="123456",
    timestamp=None,
) -> dict:
    mensagem: dict[str, object] = {
        "from": telefone,
        "id": message_id,
        "type": tipo,
        "timestamp": (
            str(int(datetime.now(timezone.utc).timestamp()))
            if timestamp is None
            else timestamp
        ),
    }
    if tipo == "text" and texto is not None:
        mensagem["text"] = {"body": texto}
    return {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": origem},
                            "messages": [mensagem],
                        }
                    }
                ]
            }
        ]
    }


async def enviar(
    factory,
    corpo,
    *,
    assinatura="auto",
    sessao=None,
    cabecalhos=None,
):
    async def _sessao():
        if sessao is not None:
            yield sessao
            return
        async with factory() as db:
            yield db

    app = FastAPI()
    app.post("/api/v1/whatsapp/webhook")(whatsapp_webhook.receber_webhook_duravel)
    app.dependency_overrides[get_db] = _sessao

    raw = (
        bytes(corpo)
        if isinstance(corpo, (bytes, bytearray))
        else json.dumps(corpo).encode()
    )
    headers = dict(cabecalhos) if cabecalhos else {}
    if assinatura == "auto":
        headers["X-Hub-Signature-256"] = assinar(raw)
    elif assinatura is not None:
        headers["X-Hub-Signature-256"] = assinatura

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http:
        return await http.post(
            "/api/v1/whatsapp/webhook", content=raw, headers=headers
        )


async def contagens(admin_engine) -> tuple[int, int]:
    async with admin_engine.connect() as db:
        inbox = await db.scalar(text("SELECT count(*) FROM whatsapp_inbox"))
        marcas = await db.scalar(
            text("SELECT count(*) FROM mensagens_whatsapp_processadas")
        )
    return int(inbox), int(marcas)


async def test_webhook_hmac_e_origem_invalidas(
    app_engine, admin_engine, monkeypatch
):
    metricas.zerar()
    factory = async_sessionmaker(app_engine)

    # Assinatura ausente -> 403
    resp = await enviar(
        factory, payload_msg("wamid.hmac-ausente"), assinatura=None
    )
    assert resp.status_code == 403
    assert await contagens(admin_engine) == (0, 0)

    # Assinatura errada -> 403
    resp = await enviar(
        factory,
        payload_msg("wamid.hmac-errada"),
        assinatura="sha256=" + "0" * 64,
    )
    assert resp.status_code == 403
    assert await contagens(admin_engine) == (0, 0)

    # Corpo assinado e alterado em 1 byte -> 403
    raw = json.dumps(payload_msg("wamid.hmac-adulterado", texto="sim")).encode()
    sig = assinar(raw)
    adulterado = raw.replace(b'"sim"', b'"sin"', 1)
    assert len(adulterado) == len(raw) and adulterado != raw
    resp = await enviar(factory, adulterado, assinatura=sig)
    assert resp.status_code == 403
    assert await contagens(admin_engine) == (0, 0)

    # Origem divergente com HMAC válido -> 200, descarte contabilizado
    resp = await enviar(
        factory, payload_msg("wamid.origem-divergente", origem="999999")
    )
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (0, 0)
    assert metricas.snapshot()["admissao_descartados"] == 1

    # Origem não configurada: HMAC válido -> 503; HMAC inválido -> 403
    with monkeypatch.context() as mp:
        mp.setattr(settings, "WHATSAPP_PHONE_NUMBER_ID", "")
        resp = await enviar(factory, payload_msg("wamid.sem-origem-valido"))
        assert resp.status_code == 503
        assert await contagens(admin_engine) == (0, 0)

        resp = await enviar(
            factory,
            payload_msg("wamid.sem-origem-invalido"),
            assinatura="sha256=" + "0" * 64,
        )
        assert resp.status_code == 403
        assert await contagens(admin_engine) == (0, 0)

    # Controle positivo com a origem correta restaurada
    resp = await enviar(factory, payload_msg("wamid.origem-valida"))
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (1, 1)


async def test_webhook_lote_vazio_status_e_nao_texto(app_engine, admin_engine):
    metricas.zerar()
    factory = async_sessionmaker(app_engine)

    status_payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": "123456"},
                            "statuses": [{"id": "x"}],
                        }
                    }
                ]
            }
        ]
    }
    for corpo in ({"entry": []}, {}, [], b"nao-e-json", status_payload):
        resp = await enviar(factory, corpo)
        assert resp.status_code == 200
        assert await contagens(admin_engine) == (0, 0)

    # Sem telefone: sem campo `from` e `from="abc"` -> 200, (0, 0), 2 descartados
    sem_from = payload_msg("wamid.sem-from")
    del sem_from["entry"][0]["changes"][0]["value"]["messages"][0]["from"]
    resp = await enviar(factory, sem_from)
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (0, 0)

    resp = await enviar(
        factory, payload_msg("wamid.from-invalido", telefone="abc")
    )
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (0, 0)
    assert metricas.snapshot()["admissao_descartados"] == 2

    # Não texto: admitida sem guardar texto (texto IS NULL)
    resp = await enviar(
        factory, payload_msg("wamid.img1", tipo="image", texto=None)
    )
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (1, 1)
    async with admin_engine.connect() as db:
        linha_img = (
            await db.execute(
                text(
                    "SELECT tipo, texto FROM whatsapp_inbox "
                    "WHERE message_id = :mid"
                ),
                {"mid": "wamid.img1"},
            )
        ).one()
    assert linha_img.tipo == "image"
    assert linha_img.texto is None

    # Texto: admitida com conteúdo guardado em whatsapp_inbox.texto
    resp = await enviar(factory, payload_msg("wamid.txt1"))
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (2, 2)
    async with admin_engine.connect() as db:
        linha_txt = (
            await db.execute(
                text(
                    "SELECT tipo, texto FROM whatsapp_inbox "
                    "WHERE message_id = :mid"
                ),
                {"mid": "wamid.txt1"},
            )
        ).one()
    assert linha_txt.tipo == "text"
    assert linha_txt.texto == "sim"

    # Ausência de emissor e LLM na assinatura do handler durável
    assert set(
        inspect.signature(whatsapp_webhook.receber_webhook_duravel).parameters
    ) == {"request", "x_hub_signature_256", "db"}


async def test_webhook_ack_duravel_e_503(
    app_engine, admin_engine, monkeypatch
):
    factory = async_sessionmaker(app_engine)

    # Falha do banco no meio (admitir_lote levanta ConnectionError) -> 503 e (0, 0)
    async def falhar_admitir(db, eventos, **kwargs):
        raise ConnectionError("falha no banco simulada")

    with monkeypatch.context() as mp:
        mp.setattr(whatsapp_webhook, "admitir_lote", falhar_admitir)
        resp = await enviar(factory, payload_msg("wamid.banco-falha"))
        assert resp.status_code == 503
    assert await contagens(admin_engine) == (0, 0)

    # Falha de commit -> 503 e rollback verificado por sessão independente
    payload = payload_msg("wamid.ack-duravel")
    async with factory() as db:
        async def falhar_commit():
            raise ConnectionError("falha simulada")

        db.commit = falhar_commit
        resp = await enviar(factory, payload, sessao=db)
        assert resp.status_code == 503
        assert await contagens(admin_engine) == (0, 0)
    assert await contagens(admin_engine) == (0, 0)

    # Reentrega da MESMA mensagem com sessão normal e verificação de ACK após commit
    commits: list[str] = []
    ordem: list[str] = []
    async with factory() as db:
        commit_real = db.commit

        async def commit_observado():
            await commit_real()
            commits.append("commit")
            ordem.append("commit")

        db.commit = commit_observado
        resp = await enviar(factory, payload, sessao=db)
        ordem.append("resposta")
        assert resp.status_code == 200
        assert await contagens(admin_engine) == (1, 1)
    assert commits == ["commit"]
    assert ordem == ["commit", "resposta"]
    assert await contagens(admin_engine) == (1, 1)

    # Reentrega duplicada (mesmo message_id) -> 200 e contagens inalteradas
    resp = await enviar(factory, payload)
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (1, 1)
