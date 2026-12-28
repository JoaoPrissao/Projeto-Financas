"""whatsapp_service.py — Orquestração da conversa do bot.

Resolve o telefone -> tenant (função SECURITY DEFINER, pré-tenant), aplica o
RLS e roda a máquina de estado (sem_pendencia / aguardando_confirmacao). Toda
query de negócio aqui já corre sob `app.current_tenant` setado.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Callable
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.deps import aplicar_tenant
from app.services.whatsapp_dominio import (
    classificar_confirmacao,
    derivar_sentido,
    extrair_codigo,
    mapear_categoria,
    normaliza_telefone,
    resolver_nome,
    resumo_intencao,
)
from app.services.whatsapp_extrator import ContextoExtracao, Extrator, ResultadoExtracao

logger = logging.getLogger(__name__)

_TZ = ZoneInfo("America/Sao_Paulo")
_TENANT_EXPR = "NULLIF(current_setting('app.current_tenant', true), '')::uuid"

_MSG_ONBOARDING = (
    "Envie o código de 6 dígitos gerado no app "
    "(Configurações → Conectar WhatsApp)."
)
_MSG_CODIGO_INVALIDO = "Código inválido ou expirado. Gere um novo no app."
_MSG_CONECTADO = (
    "WhatsApp conectado ✓ Agora é só mandar seus gastos, "
    "ex.: 'gastei 50 no mercado'."
)
_MSG_NAO_ENTENDI = "Não entendi. Tente algo como 'gastei 50 no mercado'."
MSG_SO_TEXTO = "Por ora só entendo texto — ex.: 'gastei 50 no mercado'."
_MSG_CONTA_INDISPONIVEL = (
    "A conta escolhida não está mais disponível. Envie a mensagem novamente."
)


def _hoje() -> date:
    from datetime import datetime

    return datetime.now(_TZ).date()


def _como_dict(valor) -> dict:
    return valor if isinstance(valor, dict) else json.loads(valor)


@dataclass(frozen=True)
class Vinculo:
    id: UUID
    tenant_id: UUID
    conta_id: UUID
    geracao: UUID


@dataclass(frozen=True)
class RespostaDominio:
    texto: str
    pareou: bool = False


@dataclass(frozen=True)
class PreparacaoExtracao:
    vinculo: Vinculo
    conversa: Row | None
    pendente: bool
    contexto: ContextoExtracao


async def travar_vinculo(db: AsyncSession, telefone: str) -> Vinculo | None:
    canal = (await db.execute(
        text("SELECT * FROM public.whatsapp_travar_canal(:telefone)"),
        {"telefone": telefone},
    )).one_or_none()
    if canal is None or not canal.ativo:
        return None
    return Vinculo(canal.id, canal.tenant_id, canal.conta_padrao_id, canal.geracao)


async def _ler_conversa(db: AsyncSession, telefone: str) -> Row | None:
    return (await db.execute(text(
        "SELECT id, estado, intencao, expira_em, updated_at "
        "FROM conversas_bot WHERE telefone = :telefone"
    ), {"telefone": telefone})).one_or_none()


async def preparar_mensagem(
    db: AsyncSession,
    telefone: str,
    mensagem: str,
    vinculo: Vinculo | None,
    admitida_em: datetime,
    *,
    enviada_em: datetime | None = None,
) -> RespostaDominio | PreparacaoExtracao:
    """Sob a guarda do telefone, resolve ações locais ou captura contexto para o extrator."""
    if vinculo is None:
        codigo = extrair_codigo(mensagem)
        if codigo is None:
            return RespostaDominio(_MSG_ONBOARDING)
        tenant = await db.scalar(text(
            "SELECT tenant_id FROM public.whatsapp_consumir_codigo(:codigo, :telefone)"
        ), {"codigo": codigo, "telefone": telefone})
        if tenant is None:
            return RespostaDominio(_MSG_CODIGO_INVALIDO)
        return RespostaDominio(_MSG_CONECTADO, pareou=True)

    await aplicar_tenant(db, vinculo.tenant_id)
    conversa = await _ler_conversa(db, telefone)
    pendente = bool(
        conversa is not None
        and conversa.estado == "aguardando_confirmacao"
        and conversa.expira_em is not None
        and conversa.updated_at <= admitida_em < conversa.expira_em
    )
    decisao = classificar_confirmacao(mensagem)
    if decisao != "outra":
        if not pendente or (
            enviada_em is not None and enviada_em.replace(microsecond=0) < conversa.updated_at
        ):
            return RespostaDominio(_MSG_NAO_ENTENDI)
        if decisao == "nao":
            await _limpar_pendencia(db, telefone)
            return RespostaDominio("Ok, descartei.")
        intencao = _como_dict(conversa.intencao)
        conta_id = await _conta_do_lancamento(db, vinculo, intencao)
        if conta_id is None:
            await _limpar_pendencia(db, telefone)
            return RespostaDominio(_MSG_CONTA_INDISPONIVEL)
        await _gravar_transacao(db, conta_id, intencao)
        await _limpar_pendencia(db, telefone)
        return RespostaDominio(f"Registrado ✓ {resumo_intencao(intencao)}")

    contexto = await _montar_contexto(db, vinculo.conta_id)
    return PreparacaoExtracao(vinculo, conversa, pendente, contexto)


async def conversa_igual(
    db: AsyncSession, telefone: str, preparo: PreparacaoExtracao,
) -> bool:
    await aplicar_tenant(db, preparo.vinculo.tenant_id)
    return await _ler_conversa(db, telefone) == preparo.conversa


async def aplicar_extracao(
    db: AsyncSession, telefone: str, preparo: PreparacaoExtracao, resultado: ResultadoExtracao,
) -> RespostaDominio:
    """Assume que o chamador revalidou o vínculo e a conversa na mesma transação."""
    if not resultado.entendeu:
        if preparo.pendente:
            resumo = resumo_intencao(_como_dict(preparo.conversa.intencao))
            return RespostaDominio(f"Não entendi. Você confirma: {resumo}? (sim/não)")
        return RespostaDominio(_MSG_NAO_ENTENDI)

    intencao = asdict(resultado.intencao)
    esclarecimento = await _resolver_destino(db, preparo.vinculo, intencao)
    if esclarecimento is not None:
        return esclarecimento
    await _salvar_pendencia(db, telefone, intencao)
    return RespostaDominio(f"{resumo_intencao(intencao)}\nConfirma? (sim/não)")


async def processar_mensagem(
    db: AsyncSession,
    criar_extrator: Callable[[], Extrator],
    telefone: str,
    texto: str,
) -> str:
    """Executa o domínio em uma sessão já aberta."""
    recebida_em = await db.scalar(text("SELECT clock_timestamp()"))
    telefone = normaliza_telefone(telefone)
    vinculo = await travar_vinculo(db, telefone)
    preparo = await preparar_mensagem(db, telefone, texto, vinculo, recebida_em)
    if isinstance(preparo, RespostaDominio):
        return preparo.texto
    resultado = await criar_extrator().extrair(texto, preparo.contexto)
    return (await aplicar_extracao(db, telefone, preparo, resultado)).texto


async def processar_com_sessoes(
    fabrica: async_sessionmaker[AsyncSession],
    criar_extrator: Callable[[], Extrator],
    telefone: str,
    texto: str,
) -> str:
    """Canal síncrono com extração fora da transação de domínio."""
    recebida_em = None
    telefone = normaliza_telefone(telefone)
    preparo_anterior = None
    for _ in range(2):
        async with fabrica.begin() as db:
            if recebida_em is None:
                recebida_em = await db.scalar(text("SELECT clock_timestamp()"))
            vinculo = await travar_vinculo(db, telefone)
            if preparo_anterior is not None and vinculo != preparo_anterior.vinculo:
                return "O vínculo mudou. Envie a mensagem novamente."
            preparo = await preparar_mensagem(db, telefone, texto, vinculo, recebida_em)
            if isinstance(preparo, RespostaDominio):
                return preparo.texto

        resultado = await criar_extrator().extrair(texto, preparo.contexto)
        async with fabrica.begin() as db:
            if await travar_vinculo(db, telefone) != preparo.vinculo:
                return "O vínculo mudou. Envie a mensagem novamente."
            if not await conversa_igual(db, telefone, preparo):
                preparo_anterior = preparo
                continue
            return (await aplicar_extracao(db, telefone, preparo, resultado)).texto
    return "A conversa mudou. Envie a mensagem novamente."


async def _montar_contexto(db: AsyncSession, conta_padrao_id) -> ContextoExtracao:
    categorias = [
        {"nome": r.nome, "tipo": r.tipo}
        for r in (
            await db.execute(text("SELECT nome, tipo FROM categorias"))
        ).fetchall()
    ]
    conta_nome = await _nome_conta(db, conta_padrao_id)
    contas = [{"nome": c["nome"]} for c in await _contas_ativas(db)]
    return ContextoExtracao(
        categorias=categorias, conta_padrao=conta_nome, hoje=_hoje(), contas=contas
    )


async def _nome_conta(db: AsyncSession, conta_id) -> str:
    return (
        await db.execute(text("SELECT nome FROM contas WHERE id = :id"), {"id": conta_id})
    ).scalar() or ""


async def _contas_ativas(db: AsyncSession) -> list[dict]:
    """Contas ativas do tenant corrente (a RLS filtra por tenant)."""
    return [
        {"id": r.id, "nome": r.nome}
        for r in (
            await db.execute(text("SELECT id, nome FROM contas WHERE ativo ORDER BY nome"))
        ).fetchall()
    ]


def _nomes(opcoes) -> str:
    return ", ".join(o["nome"] for o in opcoes) or "nenhuma"


async def _resolver_destino(
    db: AsyncSession, vinculo: Vinculo, intencao: dict,
) -> RespostaDominio | None:
    """Resolve conta e categoria citadas e as grava em `intencao`.

    Devolve a resposta de esclarecimento (sem pendência) se a conta não existe ou se
    conta/categoria são ambíguas; None quando resolveu. Sem menção de conta vale a
    padrão do canal (só o nome é guardado, para mostrar na confirmação).
    """
    mencao = intencao.get("conta")
    if mencao:
        contas = await _contas_ativas(db)
        conta = resolver_nome(mencao, contas)
        if conta.status == "ausente":
            return RespostaDominio(
                f"Não achei a conta '{mencao}'. Suas contas: {_nomes(contas)}."
            )
        if conta.status == "ambigua":
            return RespostaDominio(
                f"A conta '{mencao}' pode ser: {_nomes(conta.opcoes)}. "
                "Envie de novo citando o nome completo."
            )
        intencao["conta_id"] = str(conta.escolhido["id"])
        intencao["conta_nome"] = conta.escolhido["nome"]
    else:
        intencao["conta_nome"] = await _nome_conta(db, vinculo.conta_id)

    categorias = [
        c for c in await _categorias_com_id(db) if c["tipo"] == intencao["tipo"]
    ]
    categoria = resolver_nome(intencao.get("categoria"), categorias)
    if categoria.status == "ambigua":
        return RespostaDominio(
            f"A categoria '{intencao['categoria']}' pode ser: {_nomes(categoria.opcoes)}. "
            "Envie de novo citando o nome completo."
        )
    achada = categoria.escolhido
    intencao["categoria_id"] = str(achada["id"]) if achada else None
    intencao["categoria_nome"] = achada["nome"] if achada else None
    return None


async def _conta_do_lancamento(db: AsyncSession, vinculo: Vinculo, intencao: dict):
    """Conta onde gravar: a resolvida no pedido, revalidada (existe, ativa, do tenant
    pela RLS), ou a padrão do canal para pendência sem conta citada. None se a conta
    resolvida deixou de valer."""
    alvo = intencao.get("conta_id")
    if not alvo:
        return vinculo.conta_id
    return await db.scalar(
        text("SELECT id FROM contas WHERE id = :id AND ativo"), {"id": UUID(alvo)}
    )


async def _categorias_com_id(db: AsyncSession) -> list[dict]:
    return [
        {"id": r.id, "nome": r.nome, "tipo": r.tipo}
        for r in (
            await db.execute(text("SELECT id, nome, tipo FROM categorias"))
        ).fetchall()
    ]


async def _gravar_transacao(db: AsyncSession, conta_padrao_id, intencao: dict) -> None:
    if "categoria_id" in intencao:
        # Pendência da 2c: categoria já resolvida; revalida que ainda existe (e é visível).
        categoria_id = (
            await db.scalar(
                text("SELECT id FROM categorias WHERE id = :id"),
                {"id": UUID(intencao["categoria_id"])},
            )
            if intencao["categoria_id"]
            else None
        )
    else:
        # Pendência anterior à 2c: resolve pelo nome, como antes.
        categoria_id = mapear_categoria(
            intencao.get("categoria"), intencao["tipo"], await _categorias_com_id(db)
        )
    await db.execute(
        text(
            "INSERT INTO transacoes "
            "(tenant_id, conta_id, categoria_id, tipo, sentido, valor, data, descricao) "
            "VALUES ("
            f"  {_TENANT_EXPR}, :conta, :categoria, :tipo, :sentido, :valor, "
            "  :data, :descricao"
            ")"
        ),
        {
            "conta": conta_padrao_id,
            "categoria": categoria_id,
            "tipo": intencao["tipo"],
            "sentido": derivar_sentido(intencao["tipo"]),
            # asyncpg exige os tipos Python certos p/ numeric/date (a intenção
            # guarda ambos como string no JSONB).
            "valor": Decimal(intencao["valor"]),
            "data": date.fromisoformat(intencao["data"]),
            "descricao": intencao["descricao"],
        },
    )


async def _salvar_pendencia(db: AsyncSession, telefone: str, intencao: dict) -> None:
    await db.execute(
        text(
            "INSERT INTO conversas_bot "
            "(tenant_id, telefone, estado, intencao, expira_em, updated_at) "
            "SELECT "
            f"  {_TENANT_EXPR}, :tel, 'aguardando_confirmacao', "
            "  CAST(:intencao AS jsonb), relogio.agora + interval '15 minutes', relogio.agora "
            "FROM (SELECT clock_timestamp() AS agora) relogio "
            "ON CONFLICT (telefone) DO UPDATE SET "
            "  estado = 'aguardando_confirmacao', "
            "  intencao = EXCLUDED.intencao, "
            "  expira_em = EXCLUDED.expira_em, "
            "  updated_at = EXCLUDED.updated_at"
        ),
        {"tel": telefone, "intencao": json.dumps(intencao)},
    )


async def _limpar_pendencia(db: AsyncSession, telefone: str) -> None:
    await db.execute(
        text(
            "UPDATE conversas_bot SET estado = 'sem_pendencia', intencao = NULL, "
            "expira_em = NULL, updated_at = clock_timestamp() WHERE telefone = :tel"
        ),
        {"tel": telefone},
    )
