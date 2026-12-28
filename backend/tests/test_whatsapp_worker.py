"""O ACK e o efeito financeiro sobrevivem ao reinício do worker."""

import asyncio
import hashlib
import hmac
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.v1 import whatsapp_webhook
from app.core.config import settings
from app.core.database import get_db
from app.services.whatsapp_emissor import EmissorFake
from app.services.whatsapp_extrator import ExtratorFake


@pytest_asyncio.fixture
async def confirmacao(admin_engine, usuario):
    tenant = usuario["tenant_id"]
    conta = uuid4()
    telefone = "5511987654321"
    async with admin_engine.begin() as db:
        await db.execute(
            text(
                "INSERT INTO contas (id, tenant_id, nome, tipo) "
                "VALUES (:id, :tenant, 'Teste WhatsApp', 'corrente')"
            ),
            {"id": conta, "tenant": tenant},
        )
        await db.execute(
            text(
                "INSERT INTO canais_whatsapp (tenant_id, conta_padrao_id, telefone) "
                "VALUES (:tenant, :conta, :telefone)"
            ),
            {"tenant": tenant, "conta": conta, "telefone": telefone},
        )
        await db.execute(
            text(
                "INSERT INTO conversas_bot (tenant_id, telefone, estado, intencao, expira_em, updated_at) "
                "VALUES (:tenant, :telefone, 'aguardando_confirmacao', "
                "CAST(:intencao AS jsonb), now() + interval '15 minutes', "
                "date_trunc('second', now()) - interval '1 second')"
            ),
            {
                "tenant": tenant,
                "telefone": telefone,
                "intencao": json.dumps({
                    "tipo": "despesa", "valor": "50.00", "descricao": "mercado",
                    "data": "2026-11-21", "categoria": None,
                }),
            },
        )
    return telefone


async def _post_confirmacao(factory, telefone, message_id):
    async def sessao():
        async with factory() as db:
            yield db

    app = FastAPI()
    app.post("/api/v1/whatsapp/webhook")(whatsapp_webhook.receber_webhook_duravel)
    app.dependency_overrides[get_db] = sessao
    raw = json.dumps({"entry": [{"changes": [{"value": {
        "metadata": {"phone_number_id": "123456"},
        "messages": [{
            "from": telefone, "id": message_id, "type": "text",
            "timestamp": str(int(datetime.now(timezone.utc).timestamp())),
            "text": {"body": "sim"},
        }],
    }}]}]}).encode()
    assinatura = hmac.new(settings.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        return await http.post(
            "/api/v1/whatsapp/webhook", content=raw,
            headers={"X-Hub-Signature-256": f"sha256={assinatura.hexdigest()}"},
        )


async def _estado(admin_engine, message_id):
    async with admin_engine.connect() as db:
        registro = (
            await db.execute(text(
                "SELECT i.estado AS inbox, o.estado AS outbox, o.id_externo "
                "FROM mensagens_whatsapp_processadas m "
                "JOIN whatsapp_inbox i ON i.message_id = m.message_id "
                "LEFT JOIN whatsapp_outbox o ON o.inbox_id = i.id "
                "WHERE m.message_id = :id"
            ), {"id": message_id})
        ).one()
        lancamentos = await db.scalar(text("SELECT count(*) FROM transacoes"))
        pendencia = await db.scalar(text("SELECT estado FROM conversas_bot"))
    return registro, lancamentos, pendencia


def _extrator_inesperado():
    pytest.fail("Confirmar uma intenção válida não exige extrator")


async def test_tracer_ack_reinicio_confirma_uma_vez(app_engine, admin_engine, confirmacao):
    message_id = "wamid.tracer-reinicio"
    factory = async_sessionmaker(app_engine)
    assert (await _post_confirmacao(factory, confirmacao, message_id)).status_code == 200
    registro, total, pendencia = await _estado(admin_engine, message_id)
    assert registro.inbox == "pendente"
    assert registro.outbox is None
    assert total == 0
    assert pendencia == "aguardando_confirmacao"

    from app.whatsapp_worker import enviar_uma_vez, processar_uma_vez

    nova_factory = async_sessionmaker(app_engine)
    emissor = EmissorFake()
    assert await processar_uma_vez(nova_factory, _extrator_inesperado)
    assert await enviar_uma_vez(nova_factory, emissor, origem_configurada="123456")
    assert (await _post_confirmacao(factory, confirmacao, message_id)).status_code == 200
    assert not await processar_uma_vez(nova_factory, _extrator_inesperado)
    assert not await enviar_uma_vez(nova_factory, emissor, origem_configurada="123456")
    registro, total, pendencia = await _estado(admin_engine, message_id)
    assert (registro.inbox, registro.outbox) == ("concluida", "aceita")
    assert registro.id_externo
    assert total == len(emissor.enviados) == 1
    assert pendencia == "sem_pendencia"


async def test_tracer_rollback_e_commit_incerto(
    app_engine, admin_engine, confirmacao, monkeypatch,
):
    message_id = "wamid.tracer-rollback"
    factory = async_sessionmaker(app_engine)
    assert (await _post_confirmacao(factory, confirmacao, message_id)).status_code == 200

    from app import whatsapp_worker

    async def falhar_antes_da_resposta(db, *args):
        assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 1
        raise RuntimeError("falha antes da outbox")

    agora = datetime.now(timezone.utc)
    with monkeypatch.context() as mexer:
        mexer.setattr(whatsapp_worker, "_preparar_resposta", falhar_antes_da_resposta)
        with pytest.raises(RuntimeError, match="falha antes da outbox"):
            await whatsapp_worker.processar_uma_vez(
                factory, _extrator_inesperado, relogio=lambda: agora,
            )
    registro, total, pendencia = await _estado(admin_engine, message_id)
    assert registro.outbox is None
    assert total == 0
    assert pendencia == "aguardando_confirmacao"

    commits = 0

    class SessaoComAckPerdido(AsyncSession):
        async def commit(self):
            nonlocal commits
            await super().commit()
            commits += 1
            if commits == 2:
                raise ConnectionError("commit confirmado pelo banco sem retorno")

    nova_factory = async_sessionmaker(app_engine, class_=SessaoComAckPerdido)
    assert await whatsapp_worker.processar_uma_vez(
        nova_factory, _extrator_inesperado,
        relogio=lambda: agora + timedelta(seconds=61),
    )
    registro, total, pendencia = await _estado(admin_engine, message_id)
    assert (registro.inbox, registro.outbox) == ("concluida", "pendente")
    assert total == 1
    assert pendencia == "sem_pendencia"

    emissor = EmissorFake()
    assert await whatsapp_worker.enviar_uma_vez(factory, emissor, origem_configurada="123456")
    assert not await whatsapp_worker.processar_uma_vez(factory, _extrator_inesperado)
    assert not await whatsapp_worker.enviar_uma_vez(factory, emissor, origem_configurada="123456")
    assert len(emissor.enviados) == 1


async def _admitir_mensagens(factory, telefone, instante, mensagens, *, enviada_em=None):
    from app.whatsapp_worker import EventoWhatsapp, admitir_lote

    eventos = [
        EventoWhatsapp("123456", telefone, identificador, "text", mensagem, enviada_em or instante)
        for identificador, mensagem in mensagens
    ]
    async with factory.begin() as db:
        assert not await admitir_lote(db, eventos, relogio=lambda: instante)


async def _ajustar_pendencia(admin_engine, telefone, inicio, *, valor="0.01"):
    intencao = json.dumps({
        "tipo": "despesa", "valor": valor, "descricao": "teste privado",
        "data": "2026-11-21", "categoria": None,
    })
    async with admin_engine.begin() as db:
        await db.execute(text(
            "UPDATE conversas_bot SET estado = 'aguardando_confirmacao', "
            "updated_at = :inicio, expira_em = :fim, intencao = CAST(:intencao AS jsonb) "
            "WHERE telefone = :telefone"
        ), {
            "inicio": inicio, "fim": inicio + timedelta(minutes=15),
            "telefone": telefone, "intencao": intencao,
        })


async def _entrada_na_fila(admin_engine, mid):
    async with admin_engine.connect() as db:
        return (await db.execute(text(
            "SELECT i.*, o.texto AS resposta, o.geracao AS geracao_resposta, "
            "o.tenant_id AS tenant_resposta "
            "FROM whatsapp_inbox i LEFT JOIN whatsapp_outbox o ON o.inbox_id = i.id "
            "WHERE message_id = :mid"
        ), {"mid": mid})).one()


@pytest.mark.parametrize("valor", ["0.01", "19.99"])
async def test_confirmacao_dupla_uma_transacao_decimal(
    app_engine, admin_engine, confirmacao, usuario, valor,
):
    from app.whatsapp_worker import processar_uma_vez

    fabrica = async_sessionmaker(app_engine)
    agora = datetime.now(timezone.utc).replace(microsecond=0)
    await _ajustar_pendencia(admin_engine, confirmacao, agora - timedelta(seconds=5), valor=valor)
    await _admitir_mensagens(fabrica, confirmacao, agora, [("wamid.sim1", "sim"), ("wamid.sim2", "sim")])
    barreira = asyncio.Barrier(2)

    async def processar():
        await barreira.wait()
        return await processar_uma_vez(fabrica, _extrator_inesperado, relogio=lambda: agora)

    await asyncio.wait_for(asyncio.gather(processar(), processar()), timeout=10)
    await processar_uma_vez(fabrica, _extrator_inesperado, relogio=lambda: agora)
    assert not await processar_uma_vez(fabrica, _extrator_inesperado, relogio=lambda: agora)
    async with admin_engine.connect() as db:
        lancamento = (await db.execute(text(
            "SELECT t.tenant_id, t.conta_id, t.valor, t.data, t.categoria_id, c.conta_padrao_id "
            "FROM transacoes t JOIN canais_whatsapp c ON c.tenant_id = t.tenant_id"
        ))).one()
    assert lancamento.valor == Decimal(valor)
    assert lancamento.data == date(2026, 11, 21)
    assert lancamento.categoria_id is None
    assert lancamento.conta_id == lancamento.conta_padrao_id
    assert lancamento.tenant_id == usuario["tenant_id"]
    async with fabrica() as db:
        assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 0

    await _ajustar_pendencia(admin_engine, confirmacao, agora)
    await _admitir_mensagens(fabrica, confirmacao, agora, [("wamid.nao", "não")])
    assert await processar_uma_vez(fabrica, _extrator_inesperado, relogio=lambda: agora)
    fila, total, pendencia = await _estado(admin_engine, "wamid.nao")
    assert fila.inbox == "concluida" and total == 1 and pendencia == "sem_pendencia"


@pytest.mark.parametrize(
    "micros_inicio,deslocamento,segundos_meta,esperado", [
        (0, timedelta(microseconds=-1), -1, False),
        (0, timedelta(0), 0, True),
        (300_000, timedelta(seconds=2), 0, False),
        (300_000, timedelta(seconds=2), 1, True),
        (300_000, timedelta(seconds=2), -1, False),
        (0, timedelta(minutes=15, microseconds=-1), 899, True),
        (0, timedelta(minutes=15), 900, False),
        (0, timedelta(minutes=15, microseconds=1), 900, False),
    ],
)
async def test_confirmacao_no_limite_dos_15_minutos(
    app_engine, admin_engine, confirmacao, micros_inicio, deslocamento, segundos_meta, esperado,
):
    from app.whatsapp_worker import processar_uma_vez

    fabrica = async_sessionmaker(app_engine)
    segundo = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=30)
    inicio = segundo.replace(microsecond=micros_inicio)
    recebida = inicio + deslocamento
    await _ajustar_pendencia(admin_engine, confirmacao, inicio)
    mid = "wamid.borda"
    await _admitir_mensagens(
        fabrica, confirmacao, recebida, [(mid, "sim")],
        enviada_em=segundo + timedelta(seconds=segundos_meta),
    )
    assert await processar_uma_vez(
        fabrica, _extrator_inesperado, relogio=lambda: inicio + timedelta(hours=1),
    )
    fila = await _entrada_na_fila(admin_engine, mid)
    assert ("Registrado" in fila.resposta) is esperado
    assert fila.texto is None
    _, total, pendencia = await _estado(admin_engine, mid)
    assert total == int(esperado)
    assert pendencia == ("sem_pendencia" if esperado else "aguardando_confirmacao")


async def test_worker_ignora_vinculo_antigo_e_pre_vinculo(
    app_engine, admin_engine, confirmacao, usuario,
):
    from app.whatsapp_worker import processar_uma_vez

    fabrica = async_sessionmaker(app_engine)
    agora = datetime.now(timezone.utc).replace(microsecond=0)
    await _admitir_mensagens(fabrica, confirmacao, agora, [("wamid.aba", "sim")])
    telefone_novo = "5511987654322"
    async with admin_engine.begin() as db:
        canal = (await db.execute(text(
            "SELECT id, tenant_id, conta_padrao_id FROM canais_whatsapp"
        ))).one()
        outro = await db.scalar(text("INSERT INTO tenants (nome) VALUES ('Outro') RETURNING id"))
        conta = await db.scalar(text(
            "INSERT INTO contas (tenant_id, nome, tipo) "
            "VALUES (:tenant, 'Outra', 'corrente') RETURNING id"
        ), {"tenant": outro})
        for tenant, conta_id in ((outro, conta), (canal.tenant_id, canal.conta_padrao_id)):
            await db.execute(text(
                "UPDATE canais_whatsapp SET tenant_id = :tenant, conta_padrao_id = :conta "
                "WHERE id = :id"
            ), {"tenant": tenant, "conta": conta_id, "id": canal.id})
        await db.execute(text(
            "INSERT INTO codigos_pareamento "
            "(tenant_id, usuario_id, conta_padrao_id, codigo, expira_em) "
            "VALUES (:tenant, :usuario, :conta, '102938', now() + interval '10 minutes')"
        ), {"tenant": canal.tenant_id, "usuario": usuario["user_id"], "conta": canal.conta_padrao_id})
    await _admitir_mensagens(fabrica, telefone_novo, agora, [
        ("wamid.codigo", "102938"),
        ("wamid.pre", "gastei 99 no mercado"),
    ])
    for _ in range(3):
        assert await processar_uma_vez(fabrica, _extrator_inesperado, relogio=lambda: agora)
    for mid in ("wamid.aba", "wamid.pre"):
        descartada = await _entrada_na_fila(admin_engine, mid)
        assert descartada.estado == "descartada"
        assert descartada.causa == "vinculo_invalido"
        assert descartada.texto is None and descartada.resposta is None
    pareamento = await _entrada_na_fila(admin_engine, "wamid.codigo")
    assert pareamento.resposta
    assert "WhatsApp conectado" in pareamento.resposta
    assert pareamento.texto is None
    async with admin_engine.connect() as db:
        geracao = await db.scalar(text(
            "SELECT geracao FROM canais_whatsapp WHERE telefone = :telefone"
        ), {"telefone": telefone_novo})
        assert geracao is not None
        assert pareamento.geracao_resposta == geracao
        assert pareamento.tenant_resposta == usuario["tenant_id"]
        assert await db.scalar(text("SELECT count(*) FROM transacoes")) == 0

    await _admitir_mensagens(
        fabrica, telefone_novo, agora, [("wamid.pos", "gastei 1 no mercado")],
    )
    assert await processar_uma_vez(fabrica, ExtratorFake, relogio=lambda: agora)
    assert "Confirma?" in (await _entrada_na_fila(admin_engine, "wamid.pos")).resposta


@pytest.mark.parametrize("origem", ["worker", "simulacao"])
async def test_extracao_sem_lock_e_snapshot_revalidado(
    app_engine, admin_engine, confirmacao, origem,
):
    from app.api.v1.whatsapp import router
    from app.core.database import get_session_factory
    from app.services.whatsapp_extrator import get_criar_extrator
    from app.whatsapp_worker import processar_uma_vez

    fabrica = async_sessionmaker(app_engine)
    agora = datetime.now(timezone.utc).replace(microsecond=0)
    dentro, liberar = asyncio.Event(), asyncio.Event()
    primeira = "gastei 1 na primeira chamada"
    segunda = "gastei 2 na segunda chamada"
    chamadas = 0

    class ExtratorBloqueado(ExtratorFake):
        async def extrair(self, texto, contexto):
            nonlocal chamadas
            if texto == primeira:
                chamadas += 1
                dentro.set()
                await liberar.wait()
            return await super().extrair(texto, contexto)

    async def sessao():
        async with fabrica.begin() as db:
            yield db

    app = FastAPI()
    app.include_router(router, prefix="/api/v1/whatsapp")
    app.dependency_overrides[get_db] = sessao
    app.dependency_overrides[get_session_factory] = lambda: fabrica
    app.dependency_overrides[get_criar_extrator] = lambda: ExtratorBloqueado
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        async def simular(texto):
            return await http.post(
                "/api/v1/whatsapp/simulacao", json={"telefone": confirmacao, "texto": texto},
                headers={"X-Simulacao-Secret": settings.WHATSAPP_SIMULACAO_SECRET},
            )

        if origem == "worker":
            await _admitir_mensagens(fabrica, confirmacao, agora, [("wamid.stale", primeira)])
            pendente = asyncio.create_task(processar_uma_vez(
                fabrica, ExtratorBloqueado, relogio=lambda: agora,
            ))
        else:
            pendente = asyncio.create_task(simular(primeira))
        try:
            await asyncio.wait_for(dentro.wait(), timeout=3)
            rsp = await asyncio.wait_for(simular(segunda), timeout=3)
            assert rsp.status_code == 200
            assert segunda in rsp.json()["resposta"]
        finally:
            liberar.set()
            resultado = await asyncio.wait_for(pendente, timeout=5)

    if origem == "worker":
        fila = await _entrada_na_fila(admin_engine, "wamid.stale")
        assert fila.estado == "pendente" and fila.texto == primeira
        assert fila.resposta is None and fila.disponivel_em > agora
        assert chamadas == 1
    else:
        assert resultado.status_code == 200
        assert chamadas == 2  # O resultado preparado para o snapshot antigo foi descartado.


async def test_whatsapp_processamento_retry_limite_e_prazo(
    app_engine, admin_engine, confirmacao,
):
    from app.services import whatsapp_extrator
    from app.whatsapp_worker import processar_uma_vez

    erro_extracao = getattr(whatsapp_extrator, "ErroExtracao", None)
    assert erro_extracao is not None, "O retry depende de falhas de extração classificadas"

    class ExtratorFalha:
        async def extrair(self, *_):
            raise erro_extracao("extrator_indisponivel", transitorio=True)

    class ExtratorPermanente:
        async def extrair(self, *_):
            raise erro_extracao("extrator_configuracao", transitorio=False)

    fabrica = async_sessionmaker(app_engine)
    agora = datetime.now(timezone.utc).replace(microsecond=0)
    horizonte = agora + timedelta(hours=24)
    await _admitir_mensagens(fabrica, confirmacao, agora, [
        ("wamid.retry", "texto confidencial"),
        ("wamid.permanente", "outro texto confidencial"),
        ("wamid.ultimo_segundo", "ainda dentro do prazo"),
        ("wamid.expirado", "exatamente no prazo"),
        ("wamid.expirado_depois", "fora do prazo"),
    ])

    for tentativa, segundos in enumerate((2, 4, 8, 16), start=1):
        assert await processar_uma_vez(
            fabrica, ExtratorFalha, relogio=lambda: agora, jitter=lambda: 0.0,
        )
        fila = await _entrada_na_fila(admin_engine, "wamid.retry")
        assert fila.numero_tentativas == tentativa
        assert fila.estado == "pendente" and fila.texto == "texto confidencial"
        assert fila.resposta is None and fila.lease_ate is None
        agora += timedelta(seconds=segundos)
        assert fila.disponivel_em == agora
        assert not await processar_uma_vez(
            fabrica, _extrator_inesperado, relogio=lambda: agora - timedelta(microseconds=1),
        )

    assert await processar_uma_vez(fabrica, ExtratorFalha, relogio=lambda: agora)
    esgotado = await _entrada_na_fila(admin_engine, "wamid.retry")
    assert (esgotado.estado, esgotado.causa, esgotado.numero_tentativas) == (
        "falha", "tentativas_esgotadas", 5,
    )
    assert esgotado.texto is None and esgotado.resposta is None
    assert await processar_uma_vez(fabrica, ExtratorPermanente, relogio=lambda: agora)
    permanente = await _entrada_na_fila(admin_engine, "wamid.permanente")
    assert permanente.estado == "falha" and permanente.causa == "extrator_configuracao"
    assert permanente.texto is None and permanente.resposta is None

    for mid, off, extrator in (
        ("wamid.ultimo_segundo", -1, ExtratorFalha),
        ("wamid.expirado", 0, _extrator_inesperado),
        ("wamid.expirado_depois", 1, _extrator_inesperado),
    ):
        assert await processar_uma_vez(
            fabrica, extrator, relogio=lambda: horizonte + timedelta(seconds=off),
            jitter=lambda: 0.0,
        )
        fila = await _entrada_na_fila(admin_engine, mid)
        assert fila.estado == "falha" and fila.causa == "prazo_processamento"
        assert fila.texto is None and fila.resposta is None

    await _admitir_mensagens(fabrica, confirmacao, agora, [("wamid.lease", "gastei 10")])

    class ExtratorAtrasado(ExtratorFake):
        async def extrair(self, texto, contexto):
            nonlocal agora
            agora += timedelta(seconds=60)
            return await super().extrair(texto, contexto)

    assert not await processar_uma_vez(fabrica, ExtratorAtrasado, relogio=lambda: agora)
    assert (await _entrada_na_fila(admin_engine, "wamid.lease")).resposta is None
    assert await processar_uma_vez(fabrica, ExtratorFake, relogio=lambda: agora)
    assert "Confirma?" in (await _entrada_na_fila(admin_engine, "wamid.lease")).resposta
