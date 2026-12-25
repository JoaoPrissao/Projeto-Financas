"""Medição sintética da admissão durável do WhatsApp sob concorrência (evidência A2)."""

import asyncio
import statistics
import time
import warnings
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker


async def test_whatsapp_carga_sintetica_admissao(app_engine, admin_engine):
    from app.whatsapp_worker import EventoWhatsapp, PoliticaAdmissao, admitir_lote

    politica = PoliticaAdmissao(
        cota_por_janela=1000,
        ativos_por_remetente=1000,
        marcas_por_remetente=10000,
        ativos_globais=100000,
        marcas_globais=1000000,
    )
    num_remetentes = 40
    msgs_por_remetente = 10
    total_eventos = num_remetentes * msgs_por_remetente
    concorrentes = 8

    agora = datetime.now(timezone.utc)
    lotes = []
    for i in range(num_remetentes):
        remetente = f"55119960{i:05d}"
        lotes.append(
            [
                EventoWhatsapp(
                    origem="123456",
                    telefone=remetente,
                    message_id=f"wamid.carga-{remetente}-{n}",
                    tipo="text",
                    texto="sim",
                    enviada_em=agora,
                )
                for n in range(msgs_por_remetente)
            ]
        )

    factory = async_sessionmaker(app_engine)
    semaforo = asyncio.Semaphore(concorrentes)

    async def executar_lote(eventos):
        async with semaforo:
            inicio_lote = time.perf_counter()
            async with factory.begin() as db:
                reentrega = await admitir_lote(db, eventos, politica=politica)
            duracao = time.perf_counter() - inicio_lote
            assert reentrega is False
            return duracao

    inicio_total = time.perf_counter()
    duracoes = await asyncio.gather(*(executar_lote(lote) for lote in lotes))
    total = time.perf_counter() - inicio_total

    async with admin_engine.connect() as db:
        backlog_max = await db.scalar(
            text(
                "SELECT extract(epoch FROM (clock_timestamp() - min(admitida_em))) "
                "FROM whatsapp_inbox"
            )
        )
        total_inbox = await db.scalar(text("SELECT count(*) FROM whatsapp_inbox"))
        total_marcas = await db.scalar(
            text("SELECT count(*) FROM mensagens_whatsapp_processadas")
        )

    assert total_inbox == total_eventos
    assert total_marcas == total_eventos
    assert backlog_max is not None

    ordenadas = sorted(duracoes)
    eventos_por_s = total_eventos / total
    lote_mediana_s = statistics.median(duracoes)
    lote_p95_s = ordenadas[int(0.95 * (len(ordenadas) - 1))]
    backlog_max_s = float(backlog_max)

    warnings.warn(
        f"CARGA_2B eventos={total_eventos} remetentes={num_remetentes} "
        f"concorrentes={concorrentes} total_s={total:.2f} "
        f"eventos_por_s={eventos_por_s:.1f} "
        f"lote_mediana_s={lote_mediana_s:.3f} "
        f"lote_p95_s={lote_p95_s:.3f} "
        f"backlog_max_s={backlog_max_s:.2f}",
        UserWarning,
    )

    assert total < 120
