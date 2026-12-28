"""A função de deduplicação faz o claim atômico do message_id."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker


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


def _evento(message_id, telefone, agora, tipo="text"):
    from app.whatsapp_worker import EventoWhatsapp

    return EventoWhatsapp("123456", telefone, message_id, tipo, "sim", agora)


async def _admitir(factory, eventos, agora, **kwargs):
    from app.whatsapp_worker import admitir_lote

    async with factory.begin() as db:
        return await admitir_lote(db, eventos, relogio=lambda: agora, **kwargs)


async def _inventario(engine):
    async with engine.connect() as db:
        marcas = (await db.execute(text(
            "SELECT m.message_id, m.recebida_em, m.remetente_id, "
            "i.id, i.ordem, i.disponivel_em FROM mensagens_whatsapp_processadas m "
            "LEFT JOIN whatsapp_inbox i ON i.message_id = m.message_id "
            "ORDER BY m.message_id"
        ))).all()
        usos = dict((await db.execute(text(
            "SELECT telefone, ids_na_janela FROM whatsapp_remetentes"
        ))).all())
    return {m.message_id: m for m in marcas}, usos


async def test_dedupe_concorrente_sem_dupla_cota(app_engine, admin_engine):
    async with admin_engine.connect() as db:
        assert await db.scalar(text(
            "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'whatsapp_remetentes' AND column_name = 'ids_na_janela')"
        )), "A cota de admissão deve sobreviver entre sessões"
    factory = async_sessionmaker(app_engine)
    agora = datetime.now(timezone.utc)
    telefone = "5511998899001"
    evento_a = _evento("wamid.disputa", telefone, agora)
    barreira = asyncio.Barrier(2)

    async def admitir(evento):
        async with factory.begin() as db:
            from app.whatsapp_worker import admitir_lote
            await barreira.wait()
            return await admitir_lote(db, [evento], relogio=lambda: agora)

    assert await asyncio.wait_for(
        asyncio.gather(admitir(evento_a), admitir(evento_a)), timeout=10,
    ) == [False, False]
    marcas, usos = await _inventario(admin_engine)
    assert list(marcas) == ["wamid.disputa"]
    primeira = marcas["wamid.disputa"]
    assert primeira.ordem == 1
    assert primeira.recebida_em == agora
    assert usos == {telefone: 1}

    novo_prazo = agora + timedelta(seconds=90)
    async with admin_engine.begin() as db:
        await db.execute(text(
            "UPDATE whatsapp_inbox SET disponivel_em = :prazo WHERE id = :id"
        ), {"id": primeira.id, "prazo": novo_prazo})
    assert not await _admitir(factory, [evento_a], agora + timedelta(seconds=61))
    marcas, usos = await _inventario(admin_engine)
    atual = marcas["wamid.disputa"]
    assert (atual.id, atual.ordem, atual.recebida_em, atual.disponivel_em) == (
        primeira.id, 1, agora, novo_prazo,
    )
    assert atual.remetente_id is not None
    assert usos == {telefone: 1}


async def _claim(factory, agora):
    async with factory.begin() as db:
        return (await db.execute(text(
            "SELECT * FROM public.whatsapp_claim_inbox(:agora, 60)"
        ), {"agora": agora})).one_or_none()


async def test_cabeca_adiada_e_lease_vencida(app_engine, admin_engine):
    async with app_engine.connect() as db:
        assert await db.scalar(text(
            "SELECT to_regprocedure('public.whatsapp_reagendar_inbox(uuid,uuid,timestamptz,timestamptz)') IS NOT NULL"
        )), "Só o claim vigente pode reagendar a cabeça"
    factory = async_sessionmaker(app_engine)
    agora = datetime.now(timezone.utc)
    a, b = "5511998899001", "5511998899002"
    await _admitir(factory, [
        _evento("wamid.a1", a, agora), _evento("wamid.a2", a, agora),
        _evento("wamid.b1", b, agora),
    ], agora)
    marcas, _ = await _inventario(admin_engine)
    id_a, id_b = marcas["wamid.a1"].id, marcas["wamid.b1"].id

    async with admin_engine.begin() as admin:
        await admin.execute(text(
            "SELECT id FROM whatsapp_inbox WHERE id = :id FOR UPDATE"
        ), {"id": id_a})
        claim_b = await asyncio.wait_for(_claim(factory, agora), timeout=5)
        assert claim_b.id == id_b
        assert await asyncio.wait_for(_claim(factory, agora), timeout=5) is None

    claim_a = await _claim(factory, agora)
    assert claim_a.id == id_a
    expiracao = agora + timedelta(seconds=60)
    async with factory() as db:
        assert await db.scalar(text(
            "SELECT count(*) FROM public.whatsapp_validar_inbox(:id, :token, :agora)"
        ), {"id": id_a, "token": claim_a.tentativa, "agora": expiracao}) == 0
    renovados = [await _claim(factory, expiracao), await _claim(factory, expiracao)]
    assert {claim.id for claim in renovados} == {id_a, id_b}
    renovado = next(claim for claim in renovados if claim.id == id_a)
    renovado_b = next(claim for claim in renovados if claim.id == id_b)
    assert renovado.tentativa != claim_a.tentativa
    async with factory.begin() as db:
        params = {
            "id": id_a, "token": claim_a.tentativa, "agora": expiracao,
            "prazo": expiracao + timedelta(minutes=2),
        }
        assert await db.scalar(text(
            "SELECT count(*) FROM public.whatsapp_validar_inbox(:id, :token, :agora)"
        ), params) == 0
        assert not await db.scalar(text(
            "SELECT public.whatsapp_concluir_inbox(:id, :token, 'tardia', :agora)"
        ), params)
        assert not await db.scalar(text(
            "SELECT public.whatsapp_reagendar_inbox(:id, :token, :agora, :prazo)"
        ), params)
        params["token"] = renovado.tentativa
        assert await db.scalar(text(
            "SELECT public.whatsapp_reagendar_inbox(:id, :token, :agora, :prazo)"
        ), params)
        assert await db.scalar(text(
            "SELECT public.whatsapp_concluir_inbox(:id, :token, NULL, :agora)"
        ), {"id": id_b, "token": renovado_b.tentativa, "agora": expiracao})
    await _admitir(factory, [_evento("wamid.b2", b, expiracao)], expiracao)
    marcas, _ = await _inventario(admin_engine)
    assert (await _claim(factory, expiracao)).id == marcas["wamid.b2"].id
    assert await _claim(factory, expiracao) is None


async def test_whatsapp_cota_e_tetos_atomicos(app_engine, admin_engine):
    from sqlalchemy.exc import DBAPIError

    from app import whatsapp_worker

    politica_cls = getattr(whatsapp_worker, "PoliticaAdmissao", None)
    assert politica_cls is not None, "A admissão deve aceitar cotas e tetos injetáveis"
    agora = datetime.now(timezone.utc)
    a, b = "5511998899001", "5511998899002"
    politica = politica_cls(
        cota_por_janela=2, ativos_por_remetente=1, marcas_por_remetente=4,
        ativos_globais=2, marcas_globais=7,
    )

    async def admitir(itens, em=agora, regra=politica):
        return await _admitir(
            async_sessionmaker(app_engine),
            [_evento(mid, tel, em) for mid, tel in itens],
            em, politica=regra,
        )

    assert not await admitir([("wamid.a1", a), ("wamid.a2", a), ("wamid.a3", a)])
    marcas, usos = await _inventario(admin_engine)
    assert marcas["wamid.a1"].id
    assert marcas["wamid.a2"].id is None  # Backlog cheio ainda consome um ID da janela.
    assert marcas["wamid.a3"].id is None
    assert usos == {a: 2}
    assert not await admitir([("wamid.a4", a)], agora + timedelta(seconds=59))
    assert await admitir([("wamid.excesso", a), ("wamid.b1", b)], agora + timedelta(seconds=60))
    assert await admitir([("wamid.excesso", a), ("wamid.b1", b)], agora + timedelta(seconds=60))
    marcas, usos = await _inventario(admin_engine)
    assert "wamid.excesso" not in marcas
    assert all(m.remetente_id is not None for m in marcas.values())
    assert marcas["wamid.b1"].id and marcas["wamid.b1"].ordem == 1
    assert usos == {a: 2, b: 1}

    c = "5511998899003"
    with pytest.raises(DBAPIError):
        await admitir([("wamid.b2", b), ("wamid.c1", c)], agora + timedelta(seconds=60))
    mesmas_marcas, mesmos_usos = await _inventario(admin_engine)
    assert mesmas_marcas == marcas
    assert mesmos_usos == usos

    assert not await admitir([("wamid.a2", a), ("wamid.b1", b)])
    assert not await admitir([("wamid.b2", b)], agora + timedelta(seconds=60))
    assert not await admitir([("wamid.b3", b)], agora + timedelta(seconds=60))
    with pytest.raises(DBAPIError):
        await admitir([("wamid.b4", b)], agora + timedelta(seconds=60))
    assert not await admitir([("wamid.b3", b)], agora + timedelta(seconds=61))

    # Janela reinicia no limite inclusivo mesmo quando o backlog ainda está cheio.
    _, usos = await _inventario(admin_engine)
    assert usos == {a: 2, b: 2}
    assert not await admitir([("wamid.b3", b)], agora + timedelta(seconds=120))
    _, usos = await _inventario(admin_engine)
    assert usos[b] == 2
    ampliada = replace(politica, marcas_globais=8)
    assert not await admitir([("wamid.b4", b)], agora + timedelta(seconds=120), ampliada)
    _, usos = await _inventario(admin_engine)
    assert usos[b] == 1


async def test_teto_global_concorrente(app_engine, admin_engine):
    from sqlalchemy.exc import DBAPIError

    from app import whatsapp_worker

    politica_cls = getattr(whatsapp_worker, "PoliticaAdmissao", None)
    assert politica_cls is not None, "O teto global precisa ser compartilhado nas admissões"
    limite = politica_cls(ativos_globais=1, ativos_por_remetente=1)
    agora = datetime.now(timezone.utc)
    fabrica = async_sessionmaker(app_engine)
    barreira = asyncio.Barrier(2)

    async def admitir(id_mensagem, telefone):
        async with fabrica.begin() as db:
            await barreira.wait()
            return await whatsapp_worker.admitir_lote(
                db, [_evento(id_mensagem, telefone, agora)], politica=limite,
                relogio=lambda: agora,
            )

    resultados = await asyncio.wait_for(asyncio.gather(
        admitir("wamid.concorrente-a", "5511998899001"),
        admitir("wamid.concorrente-b", "5511998899002"),
        return_exceptions=True,
    ), timeout=10)
    assert sum(r is False for r in resultados) == 1
    assert sum(isinstance(r, DBAPIError) for r in resultados) == 1
    marcas, usos = await _inventario(admin_engine)
    assert len(marcas) == 1
    assert len(usos) == 1


async def test_lote_whatsapp_vazio(app_engine, admin_engine, monkeypatch):
    import hashlib
    import hmac
    import json

    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from app.api.v1 import whatsapp_webhook
    from app.core.config import settings
    from app.core.database import get_db

    fabrica = async_sessionmaker(app_engine)

    async def sessao():
        async with fabrica() as db:
            yield db

    async def enviar(http, payload):
        raw = json.dumps(payload).encode()
        assinatura = hmac.new(settings.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256)
        return await http.post(
            "/api/v1/whatsapp/webhook", content=raw,
            headers={"X-Hub-Signature-256": f"sha256={assinatura.hexdigest()}"},
        )

    app = FastAPI()
    app.post("/api/v1/whatsapp/webhook")(whatsapp_webhook.receber_webhook_duravel)
    app.dependency_overrides[get_db] = sessao
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        assert (await enviar(http, {"entry": []})).status_code == 200
        status = {"metadata": {"phone_number_id": "123456"}, "statuses": [{"id": "wamid.a"}]}
        assert (await enviar(http, {"entry": [{"changes": [{"value": status}]}]})).status_code == 200

        admitir_lote = whatsapp_webhook.admitir_lote

        async def falhar_depois_de_admitir(db, eventos, **kwargs):
            await admitir_lote(db, eventos, **kwargs)
            raise ConnectionError("falha de persistência simulada")

        agora = datetime.now(timezone.utc)
        msg = {
            "metadata": {"phone_number_id": "123456"},
            "messages": [{
                "from": "5511998899001", "id": "wamid.503", "type": "text",
                "timestamp": str(int(agora.timestamp())), "text": {"body": "sim"},
            }],
        }
        payload = {"entry": [{"changes": [{"value": msg}]}]}
        with monkeypatch.context() as mexer:
            mexer.setattr(whatsapp_webhook, "admitir_lote", falhar_depois_de_admitir)
            assert (await enviar(http, payload)).status_code == 503
        async with admin_engine.connect() as db:
            assert await db.scalar(text("SELECT count(*) FROM mensagens_whatsapp_processadas")) == 0
            assert await db.scalar(text("SELECT count(*) FROM whatsapp_inbox")) == 0
        assert (await enviar(http, payload)).status_code == 200
        async with admin_engine.connect() as db:
            assert await db.scalar(text("SELECT count(*) FROM mensagens_whatsapp_processadas")) == 1
            assert await db.scalar(text("SELECT count(*) FROM whatsapp_inbox")) == 1
