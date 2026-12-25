"""Retenção de marcas de deduplicação da fila durável do WhatsApp."""

import inspect
import logging
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.whatsapp_emissor import EmissorGraphApi
from app.whatsapp_metricas import CONTADORES, GAUGES, causa_segura, metricas
from app.whatsapp_worker import (
    EventoWhatsapp,
    PoliticaAdmissao,
    admitir_lote,
    enviar_uma_vez,
    limpar_marcas_uma_vez,
    processar_uma_vez,
)
from tests.test_whatsapp_envio_prazos import (
    _extrator_inesperado,
    _outbox,
    _post_webhook,
    confirmacao,  # noqa: F401
)


def _evento(
    message_id: str, telefone: str, enviada_em: datetime, origem: str = "123456"
) -> EventoWhatsapp:
    return EventoWhatsapp(origem, telefone, message_id, "text", "sim", enviada_em)


async def _admitir(factory, eventos, agora, **kwargs) -> bool:
    async with factory.begin() as db:
        return await admitir_lote(db, eventos, relogio=lambda: agora, **kwargs)


async def _descartar_inbox(admin_engine, *message_ids: str) -> None:
    async with admin_engine.begin() as db:
        for message_id in message_ids:
            await db.execute(
                text(
                    "UPDATE whatsapp_inbox "
                    "SET estado = 'descartada', texto = NULL, causa = 'prazo_processamento' "
                    "WHERE message_id = :m"
                ),
                {"m": message_id},
            )


async def _inserir_outbox_pendente(
    admin_engine, message_id: str, telefone: str, janela_ate: datetime
) -> None:
    async with admin_engine.begin() as db:
        await db.execute(
            text(
                "INSERT INTO whatsapp_outbox (inbox_id, destino, estado, janela_ate, texto) "
                "SELECT id, :tel, 'pendente', :janela_ate, 'resposta' "
                "FROM whatsapp_inbox WHERE message_id = :m"
            ),
            {"m": message_id, "tel": telefone, "janela_ate": janela_ate},
        )


async def _inserir_outbox_enviando(
    admin_engine,
    message_id: str,
    telefone: str,
    janela_ate: datetime,
    lease_ate: datetime,
) -> None:
    async with admin_engine.begin() as db:
        await db.execute(
            text(
                "INSERT INTO whatsapp_outbox "
                "(inbox_id, destino, estado, tentativa, lease_ate, janela_ate, texto) "
                "SELECT id, :tel, 'enviando', gen_random_uuid(), :lease, :janela_ate, 'resposta' "
                "FROM whatsapp_inbox WHERE message_id = :m"
            ),
            {
                "m": message_id,
                "tel": telefone,
                "lease": lease_ate,
                "janela_ate": janela_ate,
            },
        )


async def _estado_retencao(admin_engine):
    async with admin_engine.connect() as db:
        marcas = (
            await db.execute(
                text(
                    "SELECT message_id, recebida_em, remetente_id "
                    "FROM mensagens_whatsapp_processadas ORDER BY message_id"
                )
            )
        ).all()
        inboxes = (
            await db.execute(
                text(
                    "SELECT message_id, remetente_id, ordem, estado "
                    "FROM whatsapp_inbox ORDER BY message_id"
                )
            )
        ).all()
        outboxes = (
            await db.execute(
                text(
                    "SELECT i.message_id, o.estado "
                    "FROM whatsapp_outbox o "
                    "JOIN whatsapp_inbox i ON i.id = o.inbox_id "
                    "ORDER BY i.message_id"
                )
            )
        ).all()
        remetentes = (
            await db.execute(
                text(
                    "SELECT id, telefone, ids_na_janela, inicio_janela "
                    "FROM whatsapp_remetentes ORDER BY telefone"
                )
            )
        ).all()
    return marcas, inboxes, outboxes, remetentes


@pytest.mark.parametrize(
    "delta,esperado_apagadas,esperado_restantes",
    [
        (-1, 0, 1),
        (0, 1, 0),
        (1, 1, 0),
    ],
)
async def test_whatsapp_retencao_borda_oito_dias(
    app_engine, admin_engine, delta, esperado_apagadas, esperado_restantes
):
    fabrica = async_sessionmaker(app_engine)
    t0 = datetime.now(timezone.utc)
    tel = "5511990000001"

    assert not await _admitir(fabrica, [_evento("wamid.borda", tel, t0)], t0)
    await _descartar_inbox(admin_engine, "wamid.borda")

    apagadas = await limpar_marcas_uma_vez(
        fabrica,
        relogio=lambda: t0 + timedelta(seconds=691200 + delta),
        idade_segundos=691200,
        janela_segundos=60,
    )

    assert apagadas == esperado_apagadas
    marcas, inboxes, _, remetentes = await _estado_retencao(admin_engine)
    assert len(marcas) == esperado_restantes
    assert len(inboxes) == esperado_restantes
    assert len(remetentes) == esperado_restantes


async def test_whatsapp_retencao_preserva_pendencias_e_replay(app_engine, admin_engine):
    fabrica = async_sessionmaker(app_engine)
    t0 = datetime.now(timezone.utc)
    t1 = t0 + timedelta(days=9)
    tel = "5511990000001"
    ids = [
        "wamid.inbox-pendente",
        "wamid.outbox-pendente",
        "wamid.outbox-enviando",
        "wamid.descartada",
    ]

    assert not await _admitir(fabrica, [_evento(mid, tel, t0) for mid in ids], t0)
    await _descartar_inbox(
        admin_engine,
        "wamid.outbox-pendente",
        "wamid.outbox-enviando",
        "wamid.descartada",
    )
    janela_ate = t0 + timedelta(days=1)
    await _inserir_outbox_pendente(admin_engine, "wamid.outbox-pendente", tel, janela_ate)
    await _inserir_outbox_enviando(
        admin_engine,
        "wamid.outbox-enviando",
        tel,
        janela_ate,
        t0 + timedelta(minutes=1),
    )

    apagadas = await limpar_marcas_uma_vez(fabrica, relogio=lambda: t1)

    assert apagadas == 1
    marcas, inboxes, outboxes, remetentes = await _estado_retencao(admin_engine)
    assert {m.message_id for m in marcas} == {
        "wamid.inbox-pendente",
        "wamid.outbox-pendente",
        "wamid.outbox-enviando",
    }
    assert {i.message_id: i.estado for i in inboxes} == {
        "wamid.inbox-pendente": "pendente",
        "wamid.outbox-pendente": "descartada",
        "wamid.outbox-enviando": "descartada",
    }
    assert {o.message_id: o.estado for o in outboxes} == {
        "wamid.outbox-pendente": "pendente",
        "wamid.outbox-enviando": "enviando",
    }
    assert [r.telefone for r in remetentes] == [tel]

    assert not await _admitir(fabrica, [_evento("wamid.inbox-pendente", tel, t1)], t1)
    marcas_pos, inboxes_pos, outboxes_pos, remetentes_pos = await _estado_retencao(admin_engine)
    assert len(marcas_pos) == 3
    assert len(inboxes_pos) == 3
    assert len(outboxes_pos) == 2
    assert len(remetentes_pos) == 1


@pytest.mark.parametrize("limite", [1, 2])
async def test_whatsapp_retencao_limite_por_chamada(app_engine, admin_engine, limite):
    assert inspect.signature(limpar_marcas_uma_vez).parameters["limite"].default == 500
    fabrica = async_sessionmaker(app_engine)
    t0 = datetime.now(timezone.utc)
    t1 = t0 + timedelta(days=9)
    tel = "5511990000001"
    ids = ["wamid.lim-1", "wamid.lim-2", "wamid.lim-3"]

    assert not await _admitir(fabrica, [_evento(mid, tel, t0) for mid in ids], t0)
    await _descartar_inbox(admin_engine, *ids)

    primeira = await limpar_marcas_uma_vez(fabrica, relogio=lambda: t1, limite=limite)
    assert primeira == limite
    marcas, inboxes, _, remetentes = await _estado_retencao(admin_engine)
    assert len(marcas) == 3 - limite
    assert len(inboxes) == 3 - limite
    assert len(remetentes) == 1

    segunda = await limpar_marcas_uma_vez(fabrica, relogio=lambda: t1)
    assert segunda == 3 - limite
    marcas, inboxes, _, remetentes = await _estado_retencao(admin_engine)
    assert len(marcas) == 0
    assert len(inboxes) == 0
    assert len(remetentes) == 0


async def test_whatsapp_retencao_capacidade_por_remetente(app_engine, admin_engine):
    fabrica = async_sessionmaker(app_engine)
    t0 = datetime.now(timezone.utc)
    t1 = t0 + timedelta(days=9)
    tel_a = "5511990000001"
    tel_b = "5511990000002"
    politica = PoliticaAdmissao(marcas_por_remetente=2)

    assert not await _admitir(
        fabrica,
        [
            _evento("wamid.a1", tel_a, t0),
            _evento("wamid.a2", tel_a, t0),
            _evento("wamid.b1", tel_b, t0),
        ],
        t0,
        politica=politica,
    )
    assert await _admitir(
        fabrica, [_evento("wamid.a3", tel_a, t0)], t0, politica=politica,
    )

    marcas_iniciais, _, _, remetentes_iniciais = await _estado_retencao(admin_engine)
    assert {m.message_id for m in marcas_iniciais} == {"wamid.a1", "wamid.a2", "wamid.b1"}
    remetentes_por_tel = {r.telefone: r for r in remetentes_iniciais}
    remetente_a_id = remetentes_por_tel[tel_a].id
    remetente_b_id = remetentes_por_tel[tel_b].id

    await _descartar_inbox(admin_engine, "wamid.a1", "wamid.a2", "wamid.b1")

    apagadas = await limpar_marcas_uma_vez(fabrica, relogio=lambda: t1, limite=1)
    assert apagadas == 1
    marcas_pos_limpeza, _, _, _ = await _estado_retencao(admin_engine)
    assert {m.message_id for m in marcas_pos_limpeza} == {"wamid.a2", "wamid.b1"}

    assert not await _admitir(
        fabrica, [_evento("wamid.a3", tel_a, t1)], t1, politica=politica,
    )
    assert await _admitir(
        fabrica, [_evento("wamid.a4", tel_a, t1)], t1, politica=politica,
    )

    marcas_finais, _, _, remetentes_finais = await _estado_retencao(admin_engine)
    assert {(m.message_id, m.remetente_id) for m in marcas_finais} == {
        ("wamid.a2", remetente_a_id),
        ("wamid.a3", remetente_a_id),
        ("wamid.b1", remetente_b_id),
    }
    assert {r.telefone: r.id for r in remetentes_finais} == {
        tel_a: remetente_a_id,
        tel_b: remetente_b_id,
    }


async def test_whatsapp_retencao_replay_apos_limpeza(app_engine, admin_engine):
    fabrica = async_sessionmaker(app_engine)
    t0 = datetime.now(timezone.utc)
    t1 = t0 + timedelta(days=9)
    tel = "5511990000001"

    assert not await _admitir(fabrica, [_evento("wamid.replay", tel, t0)], t0)
    await _descartar_inbox(admin_engine, "wamid.replay")
    marcas_antes, inboxes_antes, _, remetentes_antes = await _estado_retencao(admin_engine)
    assert len(marcas_antes) == 1
    assert len(inboxes_antes) == 1
    assert len(remetentes_antes) == 1
    remetente_anterior = marcas_antes[0].remetente_id

    assert not await _admitir(
        fabrica, [_evento("wamid.replay", tel, t0)], t0 + timedelta(seconds=10),
    )
    marcas_dup, inboxes_dup, _, _ = await _estado_retencao(admin_engine)
    assert len(marcas_dup) == 1
    assert len(inboxes_dup) == 1
    assert marcas_dup[0].recebida_em == t0
    assert inboxes_dup[0].estado == "descartada"

    apagadas = await limpar_marcas_uma_vez(fabrica, relogio=lambda: t1)
    assert apagadas == 1
    marcas_vazias, inboxes_vazios, _, remetentes_vazios = await _estado_retencao(admin_engine)
    assert len(marcas_vazias) == 0
    assert len(inboxes_vazios) == 0
    assert len(remetentes_vazios) == 0

    assert not await _admitir(fabrica, [_evento("wamid.replay", tel, t1)], t1)
    marcas_depois, inboxes_depois, _, remetentes_depois = await _estado_retencao(admin_engine)
    assert len(marcas_depois) == 1
    assert len(inboxes_depois) == 1
    assert len(remetentes_depois) == 1
    assert marcas_depois[0].recebida_em == t1
    assert marcas_depois[0].remetente_id != remetente_anterior
    assert inboxes_depois[0].estado == "pendente"
    assert inboxes_depois[0].ordem == 1
    assert inboxes_depois[0].remetente_id == marcas_depois[0].remetente_id


@pytest.mark.parametrize(
    "janela_segundos,esperado_remetentes",
    [
        (10**7, 1),
        (60, 0),
    ],
)
async def test_whatsapp_retencao_remetente_depende_da_janela(
    app_engine, admin_engine, janela_segundos, esperado_remetentes
):
    fabrica = async_sessionmaker(app_engine)
    t0 = datetime.now(timezone.utc)
    t1 = t0 + timedelta(days=9)
    tel = "5511990000001"

    assert not await _admitir(fabrica, [_evento("wamid.janela", tel, t0)], t0)
    await _descartar_inbox(admin_engine, "wamid.janela")

    apagadas = await limpar_marcas_uma_vez(
        fabrica, relogio=lambda: t1, janela_segundos=janela_segundos,
    )

    assert apagadas == 1
    marcas, inboxes, _, remetentes = await _estado_retencao(admin_engine)
    assert len(marcas) == 0
    assert len(inboxes) == 0
    assert len(remetentes) == esperado_remetentes


async def test_whatsapp_retencao_remetente_permanece_com_marca_recente(
    app_engine, admin_engine
):
    fabrica = async_sessionmaker(app_engine)
    t0 = datetime.now(timezone.utc)
    t1 = t0 + timedelta(days=9)
    tel = "5511990000001"

    assert not await _admitir(fabrica, [_evento("wamid.antiga", tel, t0)], t0)
    await _descartar_inbox(admin_engine, "wamid.antiga")
    assert not await _admitir(fabrica, [_evento("wamid.recente", tel, t1)], t1)
    await _descartar_inbox(admin_engine, "wamid.recente")

    apagadas = await limpar_marcas_uma_vez(
        fabrica,
        relogio=lambda: t1 + timedelta(seconds=60),
        janela_segundos=60,
    )

    assert apagadas == 1
    marcas, inboxes, _, remetentes = await _estado_retencao(admin_engine)
    assert [m.message_id for m in marcas] == ["wamid.recente"]
    assert [i.message_id for i in inboxes] == ["wamid.recente"]
    assert [r.telefone for r in remetentes] == [tel]


def test_whatsapp_metricas_categorias_fixas():
    metricas.zerar()
    snap = metricas.snapshot()
    assert set(snap) == set(CONTADORES + GAUGES)
    assert all(valor == 0 for valor in snap.values())

    with pytest.raises(ValueError):
        metricas.incrementar("telefone_5511987654321")
    with pytest.raises(ValueError):
        metricas.definir("qualquer", 1)

    assert causa_segura("limite_taxa") == "limite_taxa"
    assert causa_segura("Erro 5511987654321 token") == "desconhecida"
    assert causa_segura("") == "desconhecida"
    assert causa_segura(None) == "nenhuma"


async def test_whatsapp_diagnostico_sem_pii(
    app_engine, admin_engine, confirmacao, caplog, monkeypatch,
):
    # O Alembic chama fileConfig com disable_existing_loggers=True na fixture de
    # sessão, desabilitando loggers importados durante a coleta.
    for nome_logger in (
        "app.whatsapp_worker",
        "app.services.whatsapp_emissor",
        "app.services.whatsapp_service",
    ):
        monkeypatch.setattr(logging.getLogger(nome_logger), "disabled", False)

    metricas.zerar()
    telefone = confirmacao
    id_a1 = "wamid.diag-aceita"
    id_a2 = "wamid.diag-permanente"
    token_sentinela = "token-sentinela-SEGREDO"
    id_externo_sentinela = "wamid.externo-SENTINELA"
    erro_sentinela = "erro SENTINELA-ERRO"
    factory = async_sessionmaker(app_engine)

    with caplog.at_level(logging.DEBUG):
        assert (
            await _post_webhook(factory, telefone, id_a1, tipo="text", texto="sim")
        ).status_code == 200
        assert (
            await _post_webhook(factory, telefone, id_a2, tipo="image", texto=None)
        ).status_code == 200

        processadas = 0
        while await processar_uma_vez(factory, _extrator_inesperado):
            processadas += 1
        assert processadas == 2

        out_a1_antes = await _outbox(admin_engine, id_a1)
        out_a2_antes = await _outbox(admin_engine, id_a2)
        assert out_a1_antes.texto and out_a2_antes.texto
        texto_a1 = out_a1_antes.texto
        texto_a2 = out_a2_antes.texto
        instante = (
            max(out_a1_antes.disponivel_em, out_a2_antes.disponivel_em)
            + timedelta(seconds=5)
        )

        chamadas = 0

        def handler(_request: httpx.Request) -> httpx.Response:
            nonlocal chamadas
            chamadas += 1
            if chamadas == 1:
                return httpx.Response(
                    200, json={"messages": [{"id": id_externo_sentinela}]},
                )
            return httpx.Response(
                401,
                json={
                    "error": {
                        "code": 190,
                        "message": f"{erro_sentinela} {telefone} {texto_a2}",
                    }
                },
            )

        emissor = EmissorGraphApi(
            token=token_sentinela,
            phone_number_id="123456",
            api_version="v22.0",
            transporte=httpx.MockTransport(handler),
            relogio=lambda: instante,
        )

        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: instante,
            jitter=lambda: 0.0, origem_configurada="123456",
        )
        assert await enviar_uma_vez(
            factory, emissor, relogio=lambda: instante,
            jitter=lambda: 0.0, origem_configurada="123456",
        )

    sentinelas = (
        telefone,
        token_sentinela,
        "SENTINELA-ERRO",
        erro_sentinela,
        texto_a1,
        texto_a2,
        id_externo_sentinela,
        id_a1,
        id_a2,
    )
    mensagens = [registro.getMessage() for registro in caplog.records]
    for sentinela in sentinelas:
        assert sentinela not in caplog.text
        for mensagem in mensagens:
            assert sentinela not in mensagem

    assert any("whatsapp_evento nome=envio_aceito" in m for m in mensagens)
    assert any("nome=envio_permanente" in m for m in mensagens)

    evento_re = re.compile(
        r"^whatsapp_evento nome=[a-z_]+ id=(-|[0-9a-f-]{36}) causa=[a-z0-9_]+$"
    )
    eventos_log = [m for m in mensagens if m.startswith("whatsapp_evento")]
    assert eventos_log
    for mensagem in eventos_log:
        assert evento_re.fullmatch(mensagem)

    snap = metricas.snapshot()
    assert set(snap) == set(CONTADORES + GAUGES)
    assert snap["inbox_claim"] == 2
    assert snap["envio_iniciado"] == 2
    assert snap["envio_aceito"] == 1
    assert snap["envio_permanente"] == 1
    assert snap["envio_incerto"] == 0
    assert snap["admissao_lotes"] >= 2

    # whatsapp_outbox.destino e whatsapp_remetentes.telefone guardam o telefone
    # por necessidade funcional até a retenção, e por isso não entram na
    # verificação de dados remanescentes abaixo.
    causa_re = re.compile(r"^[a-z0-9_]{1,64}$")
    out_a1 = await _outbox(admin_engine, id_a1)
    out_a2 = await _outbox(admin_engine, id_a2)
    assert out_a1.estado == "aceita"
    assert out_a1.texto is None
    assert out_a1.causa is None
    assert out_a2.estado == "falha"
    assert out_a2.texto is None
    assert out_a2.causa is not None
    assert causa_re.fullmatch(out_a2.causa)
    for sentinela in sentinelas:
        assert sentinela not in out_a2.causa

    async with admin_engine.connect() as db:
        linhas_inbox = (
            await db.execute(
                text("SELECT message_id, texto, causa, estado FROM whatsapp_inbox")
            )
        ).all()
    assert len(linhas_inbox) == 2
    for linha in linhas_inbox:
        if linha.estado != "pendente":
            assert linha.texto is None
