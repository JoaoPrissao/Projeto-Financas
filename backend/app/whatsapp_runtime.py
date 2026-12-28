"""Runtime do worker 2b: contrato de schema e laço supervisionado."""

from __future__ import annotations

import asyncio
import logging
import signal
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.database import async_session, engine
from app.services.whatsapp_emissor import EmissorWhatsapp, get_emissor
from app.services.whatsapp_extrator import Extrator, get_extrator_worker
from app.whatsapp_worker import (
    FabricaSessoes,
    PoliticasWhatsapp,
    Relogio,
    enviar_uma_vez,
    limpar_marcas_uma_vez,
    politicas_de_settings,
    processar_uma_vez,
)

logger = logging.getLogger(__name__)

# Códigos de saída do processo: o supervisor (Compose) reinicia qualquer um.
SAIDA_ERRO_INESPERADO = 1
SAIDA_CONTRATO_INCOMPATIVEL = 2
SAIDA_BANCO_INDISPONIVEL = 3
SAIDA_EMISSOR_NAO_CONFIGURADO = 4

CONTRATO_FUNCOES: tuple[tuple[str, int], ...] = (
    ("whatsapp_travar_telefone", 1),
    ("whatsapp_travar_canal", 1),
    ("whatsapp_consumir_codigo", 2),
    ("whatsapp_admitir", 3),
    ("whatsapp_claim_inbox", 3),
    ("whatsapp_validar_inbox", 3),
    ("whatsapp_finalizar_inbox", 6),
    ("whatsapp_concluir_inbox", 4),
    ("whatsapp_reagendar_inbox", 4),
    ("whatsapp_inbox_concluida", 2),
    ("whatsapp_iniciar_envio", 3),
    ("whatsapp_validar_envio", 3),
    ("whatsapp_resolver_envio", 7),
    ("whatsapp_recuperar_envios", 2),
    ("whatsapp_limpar_marcas", 4),
    ("whatsapp_aceitar_envio", 3),
    ("whatsapp_envio_resolvido", 2),
)

CONTRATO_TABELAS: tuple[str, ...] = (
    "whatsapp_inbox",
    "mensagens_whatsapp_processadas",
)

_CONSULTA_FUNCOES = text(
    "SELECT p.proname, p.pronargs "
    "FROM pg_proc p "
    "JOIN pg_namespace n ON n.oid = p.pronamespace "
    "WHERE n.nspname = 'public' "
    "  AND p.proname IN :nomes "
    "  AND has_function_privilege(current_user, p.oid, 'EXECUTE')"
).bindparams(bindparam("nomes", expanding=True))


class ContratoSchemaIncompativel(RuntimeError):
    """Indica ausência de funções ou tabelas exigidas pelo contrato 2b."""

    def __init__(self, faltando: Iterable[str]) -> None:
        self.faltando: tuple[str, ...] = tuple(sorted(set(faltando)))
        itens = ", ".join(self.faltando)
        super().__init__(f"contrato 2b do schema incompatível: faltando {itens}")


async def verificar_contrato_schema(
    fabrica: async_sessionmaker[AsyncSession],
) -> None:
    """Confere no catálogo do PostgreSQL as funções, permissões e tabelas do 2b."""
    faltando: list[str] = []

    async with fabrica() as db:
        if CONTRATO_FUNCOES:
            nomes = sorted({nome for nome, _ in CONTRATO_FUNCOES})
            linhas = (
                await db.execute(_CONSULTA_FUNCOES, {"nomes": nomes})
            ).all()
            presentes = {(str(nome), int(nargs)) for nome, nargs in linhas}
            for nome, nargs in CONTRATO_FUNCOES:
                if (nome, nargs) not in presentes:
                    faltando.append(f"funcao:{nome}")

        if CONTRATO_TABELAS:
            colunas = ", ".join(
                f"to_regclass(:t{i}) IS NOT NULL"
                for i in range(len(CONTRATO_TABELAS))
            )
            params = {
                f"t{i}": f"public.{tabela}"
                for i, tabela in enumerate(CONTRATO_TABELAS)
            }
            existencias = (
                await db.execute(text(f"SELECT {colunas}"), params)
            ).one()
            for tabela, existe in zip(CONTRATO_TABELAS, existencias):
                if not existe:
                    faltando.append(f"tabela:{tabela}")

        await db.rollback()

    if faltando:
        raise ContratoSchemaIncompativel(faltando)


@dataclass(frozen=True)
class PoliticaRuntime:
    poll_segundos: float = 1.0
    trabalhadores: int = 2
    backoff_max_segundos: float = 30.0
    manutencao_segundos: float = 60.0
    manutencao_lote: int = 500
    dreno_segundos: float = 20.0
    retencao_segundos: int = 8 * 24 * 60 * 60
    janela_segundos: int = 60


def politica_runtime_de_settings(cfg=None) -> PoliticaRuntime:
    """Política do laço com a limpeza lida de cfg (ou settings) no momento da chamada."""
    alvo = settings if cfg is None else cfg
    return PoliticaRuntime(
        manutencao_lote=alvo.WHATSAPP_2B_LIMPEZA_LIMITE,
        retencao_segundos=alvo.WHATSAPP_2B_RETENCAO_SEGUNDOS,
        janela_segundos=alvo.WHATSAPP_2B_JANELA_SEGUNDOS,
    )


Esperar = Callable[[float], Awaitable[None]]


def _backoff(falhas: int, maximo: float) -> float:
    """1, 2, 4, 8... segundos, limitado a `maximo`; `falhas` conta a partir de 1."""
    return min(float(2 ** min(falhas - 1, 32)), maximo)


def _registrar_indisponibilidade(exc: Exception) -> None:
    # Só o tipo: a mensagem da exceção pode trazer URL de banco ou dado do usuário.
    logger.warning("worker_indisponivel tipo=%s", type(exc).__name__)


async def _trabalhador(
    fabrica: FabricaSessoes,
    *,
    criar_extrator: Callable[[], Extrator],
    emissor: EmissorWhatsapp,
    politicas: PoliticasWhatsapp,
    parar: asyncio.Event,
    politica_runtime: PoliticaRuntime,
    esperar: Esperar,
    relogio: Relogio | None,
    origem_configurada: str | None,
) -> None:
    falhas = 0
    while not parar.is_set():
        try:
            fez = await processar_uma_vez(
                fabrica,
                criar_extrator,
                politica=politicas.processamento,
                relogio=relogio,
            )
            if not parar.is_set():
                fez_envio = await enviar_uma_vez(
                    fabrica,
                    emissor,
                    politica=politicas.envio,
                    relogio=relogio,
                    origem_configurada=origem_configurada,
                )
                fez = fez_envio or fez
        except Exception as exc:
            falhas += 1
            _registrar_indisponibilidade(exc)
            await esperar(_backoff(falhas, politica_runtime.backoff_max_segundos))
            continue
        falhas = 0
        if not fez and not parar.is_set():
            await esperar(politica_runtime.poll_segundos)


async def _manutencao(
    fabrica: FabricaSessoes,
    *,
    parar: asyncio.Event,
    politica_runtime: PoliticaRuntime,
    esperar: Esperar,
    relogio: Relogio | None,
) -> None:
    falhas = 0
    while not parar.is_set():
        try:
            await limpar_marcas_uma_vez(
                fabrica,
                relogio=relogio,
                idade_segundos=politica_runtime.retencao_segundos,
                limite=politica_runtime.manutencao_lote,
                janela_segundos=politica_runtime.janela_segundos,
            )
        except Exception as exc:
            falhas += 1
            _registrar_indisponibilidade(exc)
            await esperar(_backoff(falhas, politica_runtime.backoff_max_segundos))
            continue
        falhas = 0
        await esperar(politica_runtime.manutencao_segundos)


async def executar_worker(
    fabrica: FabricaSessoes,
    *,
    criar_extrator: Callable[[], Extrator],
    emissor: EmissorWhatsapp,
    politicas: PoliticasWhatsapp,
    parar: asyncio.Event,
    politica_runtime: PoliticaRuntime = PoliticaRuntime(),
    esperar: Esperar | None = None,
    relogio: Relogio | None = None,
    origem_configurada: str | None = None,
) -> None:
    """Roda trabalhadores e manutenção até `parar`, drenando por `dreno_segundos`."""
    await verificar_contrato_schema(fabrica)

    if esperar is None:

        async def esperar_ou_parar(segundos: float) -> None:
            try:
                await asyncio.wait_for(parar.wait(), timeout=segundos)
            except TimeoutError:
                pass

        esperar = esperar_ou_parar

    tarefas = [
        asyncio.create_task(
            _trabalhador(
                fabrica,
                criar_extrator=criar_extrator,
                emissor=emissor,
                politicas=politicas,
                parar=parar,
                politica_runtime=politica_runtime,
                esperar=esperar,
                relogio=relogio,
                origem_configurada=origem_configurada,
            )
        )
        for _ in range(politica_runtime.trabalhadores)
    ]
    tarefas.append(
        asyncio.create_task(
            _manutencao(
                fabrica,
                parar=parar,
                politica_runtime=politica_runtime,
                esperar=esperar,
                relogio=relogio,
            )
        )
    )
    aguardando_parada = asyncio.create_task(parar.wait())

    try:
        # Acorda na parada ou quando uma tarefa termina sozinha (bug, não falha de unidade).
        await asyncio.wait(
            [aguardando_parada, *tarefas], return_when=asyncio.FIRST_COMPLETED
        )
    finally:
        parar.set()
        aguardando_parada.cancel()
        _, pendentes = await asyncio.wait(
            tarefas, timeout=politica_runtime.dreno_segundos
        )
        for tarefa in pendentes:
            tarefa.cancel()
        await asyncio.gather(*pendentes, aguardando_parada, return_exceptions=True)

    # Lê todas, para nenhuma exceção ficar sem ser recuperada; relança a primeira.
    erros = [t.exception() for t in tarefas if not t.cancelled()]
    erros = [e for e in erros if e is not None]
    if erros:
        raise erros[0]


def _instalar_sinais(parar: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for sinal in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sinal, parar.set)
        except NotImplementedError:  # Windows: sem add_signal_handler no loop padrão
            pass


async def executar_processo(parar: asyncio.Event | None = None) -> int:
    """Liga o worker ao banco e ao emissor reais e devolve o código de saída.

    Só registra nomes e tipos: nada de mensagem de exceção, URL, texto ou token.
    """
    parar = parar if parar is not None else asyncio.Event()
    try:
        emissor = get_emissor()
    except RuntimeError:
        logger.error("worker_emissor_nao_configurado")
        return SAIDA_EMISSOR_NAO_CONFIGURADO

    _instalar_sinais(parar)
    try:
        await executar_worker(
            async_session,
            criar_extrator=get_extrator_worker,
            emissor=emissor,
            politicas=politicas_de_settings(),
            parar=parar,
            politica_runtime=politica_runtime_de_settings(),
            origem_configurada=settings.WHATSAPP_PHONE_NUMBER_ID,
        )
    except ContratoSchemaIncompativel as exc:
        logger.error("worker_contrato_incompativel faltando=%s", ",".join(exc.faltando))
        return SAIDA_CONTRATO_INCOMPATIVEL
    except (OSError, SQLAlchemyError) as exc:
        logger.error("worker_banco_indisponivel tipo=%s", type(exc).__name__)
        return SAIDA_BANCO_INDISPONIVEL
    except Exception as exc:
        logger.error("worker_erro_inesperado tipo=%s", type(exc).__name__)
        return SAIDA_ERRO_INESPERADO
    finally:
        await engine.dispose()
    logger.info("worker_encerrado")
    return 0


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    return asyncio.run(executar_processo())
