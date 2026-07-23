"""whatsapp_service.py — Orquestração da conversa do bot.

Resolve o telefone -> tenant (função SECURITY DEFINER, pré-tenant), aplica o
RLS e roda a máquina de estado (sem_pendencia / aguardando_confirmacao). Toda
query de negócio aqui já corre sob `app.current_tenant` setado.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from decimal import Decimal
from typing import Callable
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import aplicar_tenant
from app.services.whatsapp_dominio import (
    classificar_confirmacao,
    derivar_sentido,
    extrair_codigo,
    mapear_categoria,
    normaliza_telefone,
    resumo_intencao,
)
from app.services.whatsapp_emissor import EmissorWhatsapp
from app.services.whatsapp_extrator import ContextoExtracao, Extrator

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


def _hoje() -> date:
    from datetime import datetime

    return datetime.now(_TZ).date()


def _como_dict(valor) -> dict:
    return valor if isinstance(valor, dict) else json.loads(valor)


async def processar_mensagem(
    db: AsyncSession,
    criar_extrator: Callable[[], Extrator],
    telefone: str,
    texto: str,
) -> str:
    telefone = normaliza_telefone(telefone)
    canal = (
        await db.execute(
            text(
                "SELECT tenant_id, conta_padrao_id, ativo "
                "FROM whatsapp_resolver_canal(:t)"
            ),
            {"t": telefone},
        )
    ).fetchone()

    if canal is None or not canal.ativo:
        return await _onboarding(db, telefone, texto)

    await aplicar_tenant(db, canal.tenant_id)
    return await _fluxo_mensagem(
        db, criar_extrator, telefone, canal.conta_padrao_id, texto
    )


async def _onboarding(db: AsyncSession, telefone: str, texto: str) -> str:
    codigo = extrair_codigo(texto)
    if codigo is None:
        return _MSG_ONBOARDING
    row = (
        await db.execute(
            text("SELECT tenant_id FROM whatsapp_consumir_codigo(:c, :t)"),
            {"c": codigo, "t": telefone},
        )
    ).fetchone()
    return _MSG_CONECTADO if row is not None else _MSG_CODIGO_INVALIDO


async def _fluxo_mensagem(
    db: AsyncSession,
    criar_extrator: Callable[[], Extrator],
    telefone: str,
    conta_padrao_id,
    texto: str,
) -> str:
    conversa = (
        await db.execute(
            text(
                "SELECT estado, intencao, (expira_em > now()) AS valida "
                "FROM conversas_bot WHERE telefone = :t"
            ),
            {"t": telefone},
        )
    ).fetchone()
    pendente = (
        conversa is not None
        and conversa.estado == "aguardando_confirmacao"
        and conversa.valida
    )

    if pendente:
        decisao = classificar_confirmacao(texto)
        if decisao == "sim":
            intencao = _como_dict(conversa.intencao)
            await _gravar_transacao(db, conta_padrao_id, intencao)
            await _limpar_pendencia(db, telefone)
            return f"Registrado ✓ {resumo_intencao(intencao)}"
        if decisao == "nao":
            await _limpar_pendencia(db, telefone)
            return "Ok, descartei."
        # "outra" -> cai para re-extração abaixo.

    contexto = await _montar_contexto(db, conta_padrao_id)
    extrator = criar_extrator()
    resultado = await extrator.extrair(texto, contexto)
    if not resultado.entendeu:
        if pendente:
            resumo = resumo_intencao(_como_dict(conversa.intencao))
            return f"Não entendi. Você confirma: {resumo}? (sim/não)"
        return _MSG_NAO_ENTENDI

    intencao = {
        "tipo": resultado.intencao.tipo,
        "valor": resultado.intencao.valor,
        "descricao": resultado.intencao.descricao,
        "categoria": resultado.intencao.categoria,
        "data": resultado.intencao.data,
    }
    await _salvar_pendencia(db, telefone, intencao)
    return f"{resumo_intencao(intencao)}\nConfirma? (sim/não)"


async def _montar_contexto(db: AsyncSession, conta_padrao_id) -> ContextoExtracao:
    categorias = [
        {"nome": r.nome, "tipo": r.tipo}
        for r in (
            await db.execute(text("SELECT nome, tipo FROM categorias"))
        ).fetchall()
    ]
    conta_nome = (
        await db.execute(
            text("SELECT nome FROM contas WHERE id = :id"), {"id": conta_padrao_id}
        )
    ).scalar() or ""
    return ContextoExtracao(
        categorias=categorias, conta_padrao=conta_nome, hoje=_hoje()
    )


async def _categorias_com_id(db: AsyncSession) -> list[dict]:
    return [
        {"id": r.id, "nome": r.nome, "tipo": r.tipo}
        for r in (
            await db.execute(text("SELECT id, nome, tipo FROM categorias"))
        ).fetchall()
    ]


async def _gravar_transacao(db: AsyncSession, conta_padrao_id, intencao: dict) -> None:
    categorias = await _categorias_com_id(db)
    categoria_id = mapear_categoria(
        intencao.get("categoria"), intencao["tipo"], categorias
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
            "VALUES ("
            f"  {_TENANT_EXPR}, :tel, 'aguardando_confirmacao', "
            "  CAST(:intencao AS jsonb), now() + interval '15 minutes', now()"
            ") "
            "ON CONFLICT (telefone) DO UPDATE SET "
            "  estado = 'aguardando_confirmacao', "
            "  intencao = EXCLUDED.intencao, "
            "  expira_em = EXCLUDED.expira_em, "
            "  updated_at = now()"
        ),
        {"tel": telefone, "intencao": json.dumps(intencao)},
    )


async def _limpar_pendencia(db: AsyncSession, telefone: str) -> None:
    await db.execute(
        text(
            "UPDATE conversas_bot SET estado = 'sem_pendencia', intencao = NULL, "
            "expira_em = NULL, updated_at = now() WHERE telefone = :tel"
        ),
        {"tel": telefone},
    )


async def processar_webhook(
    session_factory,
    criar_extrator: Callable[[], Extrator],
    emissor: EmissorWhatsapp,
    telefone: str,
    tipo: str,
    texto: str | None,
) -> None:
    """Roda fora do ciclo do request (BackgroundTask): abre a própria sessão,
    obtém a resposta do cérebro (ou a orientação de não-texto) e a envia."""
    try:
        if tipo != "text":
            resposta = MSG_SO_TEXTO
        else:
            async with session_factory() as db:
                try:
                    resposta = await processar_mensagem(
                        db, criar_extrator, telefone, texto or ""
                    )
                    await db.commit()
                except Exception:
                    await db.rollback()
                    raise
    except Exception:
        logger.exception("Falha ao processar mensagem do webhook.")
        return

    try:
        await emissor.enviar(telefone, resposta)
    except Exception:
        logger.exception("Falha ao enviar resposta pelo WhatsApp.")
