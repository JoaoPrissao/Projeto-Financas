"""Operações da fila durável, com sessões próprias para claim, efeito e envio."""

import asyncio
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from random import random
from typing import Callable

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.services.whatsapp_emissor import (
    ACEITO,
    INCERTO,
    PERMANENTE,
    REJEICAO_TEMPORARIA,
    EmissorWhatsapp,
)
from app.services.whatsapp_extrator import ErroExtracao, Extrator
from app.services.whatsapp_service import (
    MSG_SO_TEXTO,
    RespostaDominio,
    Vinculo,
    aplicar_extracao,
    conversa_igual,
    preparar_mensagem,
)
from app.whatsapp_metricas import metricas, registrar

logger = logging.getLogger(__name__)

LEASE_INBOX_SEGUNDOS = 60

FabricaSessoes = async_sessionmaker[AsyncSession]
Relogio = Callable[[], datetime]


@dataclass(frozen=True)
class PoliticaAdmissao:
    janela_segundos: int = 60
    cota_por_janela: int = 10
    ativos_por_remetente: int = 20
    marcas_por_remetente: int = 1_000
    ativos_globais: int = 1_000
    marcas_globais: int = 100_000
    idade_maxima_segundos: int = 7 * 24 * 60 * 60
    adiantamento_segundos: int = 60


@dataclass(frozen=True)
class PoliticaProcessamento:
    lease_segundos: int = LEASE_INBOX_SEGUNDOS
    max_tentativas: int = 5
    prazo_segundos: int = 24 * 60 * 60
    timeout_extracao_segundos: int = 15
    backoff_base_segundos: int = 2
    backoff_max_segundos: int = 300


@dataclass(frozen=True)
class PoliticaEnvio:
    lease_segundos: int = 30
    max_tentativas: int = 5
    prazo_http_segundos: int = 10
    espera_locks_segundos: int = 5
    backoff_base_segundos: int = 2
    backoff_max_segundos: int = 300


@dataclass(frozen=True)
class EventoWhatsapp:
    origem: str
    telefone: str
    message_id: str
    tipo: str
    texto: str | None
    enviada_em: datetime


@dataclass(frozen=True)
class PoliticasWhatsapp:
    admissao: PoliticaAdmissao
    processamento: PoliticaProcessamento
    envio: PoliticaEnvio


def politicas_de_settings(cfg=None) -> PoliticasWhatsapp:
    """Monta as políticas da fila durável lendo cfg no momento da chamada."""
    alvo = settings if cfg is None else cfg
    return PoliticasWhatsapp(
        admissao=PoliticaAdmissao(
            janela_segundos=alvo.WHATSAPP_2B_JANELA_SEGUNDOS,
            cota_por_janela=alvo.WHATSAPP_2B_COTA_POR_JANELA,
            ativos_por_remetente=alvo.WHATSAPP_2B_ATIVOS_POR_REMETENTE,
            marcas_por_remetente=alvo.WHATSAPP_2B_MARCAS_POR_REMETENTE,
            ativos_globais=alvo.WHATSAPP_2B_ATIVOS_GLOBAIS,
            marcas_globais=alvo.WHATSAPP_2B_MARCAS_GLOBAIS,
            idade_maxima_segundos=alvo.WHATSAPP_2B_IDADE_MAXIMA_SEGUNDOS,
            adiantamento_segundos=alvo.WHATSAPP_2B_ADIANTAMENTO_SEGUNDOS,
        ),
        processamento=PoliticaProcessamento(
            lease_segundos=alvo.WHATSAPP_2B_LEASE_SEGUNDOS,
            max_tentativas=alvo.WHATSAPP_2B_MAX_TENTATIVAS,
            prazo_segundos=alvo.WHATSAPP_2B_PRAZO_SEGUNDOS,
            timeout_extracao_segundos=alvo.WHATSAPP_2B_TIMEOUT_EXTRACAO_SEGUNDOS,
            backoff_base_segundos=alvo.WHATSAPP_2B_BACKOFF_BASE_SEGUNDOS,
            backoff_max_segundos=alvo.WHATSAPP_2B_BACKOFF_MAX_SEGUNDOS,
        ),
        envio=PoliticaEnvio(
            lease_segundos=alvo.WHATSAPP_2B_ENVIO_LEASE_SEGUNDOS,
            max_tentativas=alvo.WHATSAPP_2B_ENVIO_MAX_TENTATIVAS,
            prazo_http_segundos=alvo.WHATSAPP_2B_ENVIO_PRAZO_HTTP_SEGUNDOS,
            espera_locks_segundos=alvo.WHATSAPP_2B_ENVIO_ESPERA_LOCKS_SEGUNDOS,
            backoff_base_segundos=alvo.WHATSAPP_2B_ENVIO_BACKOFF_BASE_SEGUNDOS,
            backoff_max_segundos=alvo.WHATSAPP_2B_ENVIO_BACKOFF_MAX_SEGUNDOS,
        ),
    )


async def admitir_lote(
    db: AsyncSession,
    eventos: list[EventoWhatsapp],
    *,
    politica: PoliticaAdmissao = PoliticaAdmissao(),
    relogio: Relogio | None = None,
) -> bool:
    """Grava o lote na transação do chamador e indica necessidade de reentrega."""
    if not eventos:
        return False
    registros = [
        {**asdict(e), "enviada_em": e.enviada_em.isoformat()}
        for e in eventos
    ]
    try:
        reentrega = await db.scalar(
            text(
                "SELECT public.whatsapp_admitir("
                "CAST(:eventos AS jsonb), :agora, CAST(:politica AS jsonb))"
            ),
            {
                "eventos": json.dumps(registros),
                "agora": relogio() if relogio else None,
                "politica": json.dumps(asdict(politica)),
            },
        )
    except DBAPIError as exc:
        if _tem_sqlstate(exc, "P0001"):
            registrar(logger, "admissao_saturacao", nivel=logging.WARNING)
        raise
    registrar(logger, "admissao_lotes")
    metricas.incrementar("admissao_eventos", len(eventos))
    if reentrega:
        registrar(logger, "admissao_reentrega", nivel=logging.WARNING)
    return reentrega


async def _agora(db: AsyncSession, relogio: Relogio | None) -> datetime:
    if relogio:
        return relogio()
    return await db.scalar(text("SELECT clock_timestamp()"))


def _tem_sqlstate(exc: DBAPIError, codigo: str) -> bool:
    orig = exc.orig
    if orig is None:
        return False
    if (getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)) == codigo:
        return True
    causa = getattr(orig, "__cause__", None)
    return (getattr(causa, "sqlstate", None) or getattr(causa, "pgcode", None)) == codigo


def _eh_lock_timeout(exc: DBAPIError) -> bool:
    return _tem_sqlstate(exc, "55P03")


async def _validar_claim(db: AsyncSession, claim, relogio: Relogio | None):
    return (await db.execute(
        text("SELECT * FROM public.whatsapp_validar_inbox(:id, :tentativa, :agora)"),
        {"id": claim.id, "tentativa": claim.tentativa, "agora": relogio() if relogio else None},
    )).one_or_none()


async def _preparar_resposta(db, claim, resposta, agora, causa) -> bool:
    return await db.scalar(
        text(
            "SELECT public.whatsapp_finalizar_inbox("
            ":id, :tentativa, :resposta, :agora, :causa, :pareou)"
        ),
        {
            "id": claim.id, "tentativa": claim.tentativa, "agora": agora, "causa": causa,
            "resposta": resposta.texto if resposta else None,
            "pareou": resposta.pareou if resposta else False,
        },
    )


def _registrar_conclusao_inbox(claim, causa: str | None) -> None:
    if causa is None:
        registrar(logger, "inbox_concluida", id_interno=claim.id)
    else:
        registrar(logger, "inbox_terminal_com_causa", id_interno=claim.id, causa=causa)


async def _concluir(
    db, fabrica, claim, relogio: Relogio | None, *,
    resposta: RespostaDominio | None = None, causa: str | None = None,
    prazo: datetime | None = None,
) -> bool:
    if prazo is not None and await _agora(db, relogio) >= prazo:
        return False  # O contexto da sessão desfaz qualquer efeito que cruzou o prazo.
    if not await _preparar_resposta(db, claim, resposta, relogio() if relogio else None, causa):
        return False
    try:
        await db.commit()
    except Exception:
        # A confirmação do commit pode se perder após o PostgreSQL gravar o efeito.
        await db.close()
        async with fabrica() as leitura:
            if await leitura.scalar(
                text("SELECT public.whatsapp_inbox_concluida(:id, :tentativa)"),
                {"id": claim.id, "tentativa": claim.tentativa},
            ):
                _registrar_conclusao_inbox(claim, causa)
                return True
        raise
    _registrar_conclusao_inbox(claim, causa)
    return True


def _causa_terminal(entrada, claim, agora: datetime, prazo: datetime) -> str | None:
    if not entrada.vinculo_valido:
        return "vinculo_invalido"
    if agora >= prazo:
        return "prazo_processamento"
    if claim.esgotada:
        return "tentativas_esgotadas"
    return None


async def _tratar_falha(
    db, fabrica, claim, falha: ErroExtracao, prazo: datetime,
    politica: PoliticaProcessamento, relogio: Relogio | None, jitter: Callable[[], float],
) -> bool:
    causa = falha.codigo
    if falha.transitorio:
        if claim.numero_tentativas >= politica.max_tentativas:
            causa = "tentativas_esgotadas"
        else:
            agora = await _agora(db, relogio)
            base = min(
                politica.backoff_max_segundos,
                politica.backoff_base_segundos * 2 ** (claim.numero_tentativas - 1),
            )
            atraso = min(politica.backoff_max_segundos, base * (1 + 0.25 * jitter()))
            proxima = agora + timedelta(seconds=atraso)
            if proxima < prazo:
                reagendada = await db.scalar(
                    text(
                        "SELECT public.whatsapp_reagendar_inbox("
                        ":id, :tentativa, :agora, :proxima)"
                    ),
                    {
                        "id": claim.id, "tentativa": claim.tentativa,
                        "agora": relogio() if relogio else None, "proxima": proxima,
                    },
                )
                if reagendada:
                    await db.commit()
                    registrar(logger, "inbox_reagendada", id_interno=claim.id, causa=causa)
                return reagendada
            causa = "prazo_processamento"
    return await _concluir(db, fabrica, claim, relogio, causa=causa)


async def processar_uma_vez(
    fabrica: FabricaSessoes,
    criar_extrator: Callable[[], Extrator],
    *,
    politica: PoliticaProcessamento = PoliticaProcessamento(),
    relogio: Relogio | None = None,
    jitter: Callable[[], float] = random,
) -> bool:
    async with fabrica() as db:
        claim = (await db.execute(
            text("SELECT * FROM public.whatsapp_claim_inbox(:agora, :lease, :max_tentativas)"),
            {
                "agora": relogio() if relogio else None, "lease": politica.lease_segundos,
                "max_tentativas": politica.max_tentativas,
            },
        )).one_or_none()
        await db.commit()
    if claim is None:
        return False
    registrar(logger, "inbox_claim", id_interno=claim.id)
    metricas.definir("inbox_tentativas", claim.numero_tentativas)

    async with fabrica() as db:
        entrada = await _validar_claim(db, claim, relogio)
        if entrada is None:
            return False
        agora = await _agora(db, relogio)
        metricas.definir(
            "inbox_idade_segundos",
            max(0, int((agora - entrada.admitida_em).total_seconds())),
        )
        prazo = entrada.admitida_em + timedelta(seconds=politica.prazo_segundos)
        motivo = _causa_terminal(entrada, claim, agora, prazo)
        if motivo:
            return await _concluir(db, fabrica, claim, relogio, causa=motivo)
        if entrada.tipo != "text":
            return await _concluir(
                db, fabrica, claim, relogio, resposta=RespostaDominio(MSG_SO_TEXTO), prazo=prazo,
            )

        vinculo = (
            Vinculo(entrada.canal_id, entrada.tenant_id, entrada.conta_id, entrada.geracao)
            if entrada.canal_id else None
        )
        preparo = await preparar_mensagem(
            db, entrada.telefone, entrada.texto or "", vinculo, entrada.admitida_em,
            enviada_em=entrada.enviada_em,
        )
        if isinstance(preparo, RespostaDominio):
            return await _concluir(db, fabrica, claim, relogio, resposta=preparo, prazo=prazo)

    falha = None
    try:
        async with asyncio.timeout(politica.timeout_extracao_segundos):
            resultado = await criar_extrator().extrair(entrada.texto or "", preparo.contexto)
    except TimeoutError:
        falha = ErroExtracao("extrator_timeout", transitorio=True)
    except ErroExtracao as erro:
        falha = erro

    async with fabrica() as db:
        atual = await _validar_claim(db, claim, relogio)
        if atual is None:
            return False
        motivo = _causa_terminal(atual, claim, await _agora(db, relogio), prazo)
        if motivo:
            return await _concluir(db, fabrica, claim, relogio, causa=motivo)
        if not await conversa_igual(db, entrada.telefone, preparo):
            falha = ErroExtracao("conversa_alterada", transitorio=True)
        if falha:
            return await _tratar_falha(db, fabrica, claim, falha, prazo, politica, relogio, jitter)

        resposta = await aplicar_extracao(db, entrada.telefone, preparo, resultado)
        return await _concluir(db, fabrica, claim, relogio, resposta=resposta, prazo=prazo)


def _registrar_desfecho_envio(envio, resultado: str, causa: str | None) -> None:
    if resultado == ACEITO:
        registrar(logger, "envio_aceito", id_interno=envio.id)
    elif resultado == REJEICAO_TEMPORARIA:
        nome = "envio_lock_timeout" if causa == "lock_timeout" else "envio_reagendado"
        registrar(logger, nome, id_interno=envio.id, causa=causa)
    elif resultado == PERMANENTE:
        registrar(
            logger, "envio_permanente",
            id_interno=envio.id, causa=causa, nivel=logging.WARNING,
        )
    elif resultado == INCERTO:
        registrar(
            logger, "envio_incerto",
            id_interno=envio.id, causa=causa, nivel=logging.WARNING,
        )
    elif resultado == "vinculo_invalido":
        registrar(
            logger, "envio_vinculo_invalido",
            id_interno=envio.id, causa=causa, nivel=logging.WARNING,
        )


async def enviar_uma_vez(
    fabrica: FabricaSessoes,
    emissor: EmissorWhatsapp,
    *,
    politica: PoliticaEnvio = PoliticaEnvio(),
    relogio: Relogio | None = None,
    origem_configurada: str | None = None,
    jitter: Callable[[], float] = random,
) -> bool:
    origem_esperada = (
        settings.WHATSAPP_PHONE_NUMBER_ID
        if origem_configurada is None
        else origem_configurada
    )

    async with fabrica() as db:
        recuperados = await db.scalar(
            text("SELECT public.whatsapp_recuperar_envios(:agora, 100)"),
            {"agora": relogio() if relogio else None},
        )
        envio = (await db.execute(
            text("SELECT * FROM public.whatsapp_iniciar_envio(:lease, :max, :agora)"),
            {
                "lease": politica.lease_segundos,
                "max": politica.max_tentativas,
                "agora": relogio() if relogio else None,
            },
        )).one_or_none()
        await db.commit()
    if isinstance(recuperados, int) and not isinstance(recuperados, bool) and recuperados > 0:
        registrar(logger, "envio_recuperado", n=recuperados)
    if envio is None:
        return False
    registrar(logger, "envio_iniciado", id_interno=envio.id)
    metricas.definir("envio_tentativas", envio.numero_tentativas)

    id_externo: str | None = None
    retry_after: timedelta | None = None
    lock_timeout_ms = int(politica.espera_locks_segundos) * 1000

    async with fabrica() as db:
        await db.execute(text(f"SET LOCAL lock_timeout = '{lock_timeout_ms}ms'"))
        try:
            validacao = (await db.execute(
                text("SELECT * FROM public.whatsapp_validar_envio(:id, :tentativa, :agora)"),
                {
                    "id": envio.id,
                    "tentativa": envio.tentativa,
                    "agora": relogio() if relogio else None,
                },
            )).one_or_none()
        except DBAPIError as exc:
            if not _eh_lock_timeout(exc):
                raise
            await db.rollback()
            resultado, causa = REJEICAO_TEMPORARIA, "lock_timeout"
            agora_validar = await _agora(db, relogio)
        else:
            if validacao is None:
                await db.rollback()
                return False

            agora_validar = validacao.agora
            if not validacao.vinculo_valido:
                resultado, causa = "vinculo_invalido", "vinculo_invalido"
            elif not origem_esperada or validacao.origem != origem_esperada:
                resultado = PERMANENTE
                causa = "origem_divergente" if origem_esperada else "configuracao"
            elif agora_validar >= validacao.janela_ate:
                resultado, causa = PERMANENTE, "janela_expirada"
            elif agora_validar >= validacao.lease_ate:
                await db.rollback()
                return False
            else:
                prazo = min(
                    politica.prazo_http_segundos,
                    (validacao.lease_ate - agora_validar).total_seconds(),
                    (validacao.janela_ate - agora_validar).total_seconds(),
                )
                try:
                    r = await emissor.enviar(
                        validacao.destino, validacao.texto, prazo_segundos=prazo,
                    )
                except Exception:
                    resultado, causa = INCERTO, "emissor_excecao"
                else:
                    if r.desfecho == ACEITO:
                        if r.id_externo:
                            resultado, causa = ACEITO, r.motivo
                            id_externo = r.id_externo
                        else:
                            resultado, causa = INCERTO, "aceite_sem_id"
                    else:
                        resultado, causa = r.desfecho, r.motivo
                        retry_after = r.retry_after
        await db.rollback()

    proxima: datetime | None = None
    if resultado == REJEICAO_TEMPORARIA:
        base = min(
            politica.backoff_max_segundos,
            politica.backoff_base_segundos * 2 ** (envio.numero_tentativas - 1),
        )
        atraso = min(politica.backoff_max_segundos, base * (1 + 0.25 * jitter()))
        proxima = agora_validar + max(
            timedelta(seconds=atraso), retry_after or timedelta(0),
        )

    async with fabrica() as db:
        if resultado == ACEITO:
            resolvido = await db.scalar(
                text(
                    "SELECT public.whatsapp_aceitar_envio(:id, :tentativa, :id_externo)"
                ),
                {
                    "id": envio.id,
                    "tentativa": envio.tentativa,
                    "id_externo": id_externo,
                },
            )
        else:
            resolvido = await db.scalar(
                text(
                    "SELECT public.whatsapp_resolver_envio("
                    ":id, :tentativa, :resultado, :causa, "
                    "CAST(:proxima AS timestamptz), :max, :agora)"
                ),
                {
                    "id": envio.id,
                    "tentativa": envio.tentativa,
                    "resultado": resultado,
                    "causa": causa,
                    "proxima": proxima,
                    "max": politica.max_tentativas,
                    "agora": relogio() if relogio else None,
                },
            )
        if not resolvido:
            return False
        try:
            await db.commit()
        except Exception:
            # A confirmação do commit pode se perder após o PostgreSQL gravar o efeito.
            await db.close()
            async with fabrica() as leitura:
                if await leitura.scalar(
                    text("SELECT public.whatsapp_envio_resolvido(:id, :tentativa)"),
                    {"id": envio.id, "tentativa": envio.tentativa},
                ):
                    _registrar_desfecho_envio(envio, resultado, causa)
                    return True
            raise
        _registrar_desfecho_envio(envio, resultado, causa)
        return True


async def limpar_marcas_uma_vez(
    fabrica: FabricaSessoes,
    *,
    relogio: Relogio | None = None,
    idade_segundos: int = 8 * 24 * 60 * 60,
    limite: int = 500,
    janela_segundos: int = 60,
) -> int:
    """Apaga marcas vencidas sem trabalho ativo; devolve quantas apagou."""
    async with fabrica() as db:
        apagadas = await db.scalar(
            text(
                "SELECT public.whatsapp_limpar_marcas("
                ":agora, :idade, :limite, :janela)"
            ),
            {
                "agora": relogio() if relogio else None,
                "idade": idade_segundos,
                "limite": limite,
                "janela": janela_segundos,
            },
        )
        await db.commit()
    total = int(apagadas)
    if total > 0:
        registrar(logger, "marcas_limpas", n=total)
    return total


def main() -> int:
    """Entrypoint do processo: python -m app.whatsapp_worker."""
    # Import tardio: o runtime importa as unidades deste módulo.
    from app.whatsapp_runtime import main as executar_runtime

    return executar_runtime()


if __name__ == "__main__":
    raise SystemExit(main())
