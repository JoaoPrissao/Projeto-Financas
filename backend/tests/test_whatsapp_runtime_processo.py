"""Provas de processo do worker 2b e do servidor empacotado, com fakes.

Cada processo filho recebe um ambiente montado aqui: bancos de teste, token do
emissor sentinela e nenhuma credencial real.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.services.whatsapp_emissor import EmissorFake
from app.whatsapp_runtime import PoliticaRuntime, executar_worker
from app.whatsapp_worker import EventoWhatsapp, admitir_lote, politicas_de_settings

BACKEND = Path(__file__).resolve().parents[1]
TOKEN_EMISSOR = "token-sentinela-emissor"
TOKEN_VERIFICACAO = "token-sentinela-verificacao-7f3a9c"
SENHA_APP = os.getenv("APP_DB_PASSWORD", "financas_app_dev")


def _ambiente_filho(url_banco: str, **extra: str) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        DATABASE_URL=url_banco,
        DATABASE_URL_ADMIN=url_banco,
        AMBIENTE="dev",
        WHATSAPP_TOKEN=TOKEN_EMISSOR,
        WHATSAPP_PHONE_NUMBER_ID="123456",
        OPENAI_API_KEY="",
        **extra,
    )
    return env


def _url_asyncpg(url) -> str:
    return url.set(drivername="postgresql+asyncpg").render_as_string(hide_password=False)


def _rodar_worker(url_banco: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "app.whatsapp_worker"],
        cwd=BACKEND,
        env=_ambiente_filho(url_banco),
        capture_output=True,
        text=True,
        timeout=60,
    )


def _afirmar_log_sanitizado(saida: str) -> None:
    assert "postgresql" not in saida.lower()
    assert SENHA_APP not in saida
    assert TOKEN_EMISSOR not in saida
    assert "Traceback" not in saida


def test_whatsapp_worker_recusa_schema_legado(banco_migracao):
    _, app, migrar = banco_migracao
    migrar("f7a3c9e1b2d5")

    resultado = _rodar_worker(_url_asyncpg(app.url))
    saida = resultado.stdout + resultado.stderr

    assert resultado.returncode == 2, saida
    assert "worker_contrato_incompativel" in saida
    assert "funcao:whatsapp_claim_inbox" in saida
    assert "tabela:whatsapp_inbox" in saida
    assert "worker_encerrado" not in saida
    _afirmar_log_sanitizado(saida)


def test_whatsapp_worker_recusa_contrato_incompleto(banco_migracao):
    admin, app, migrar = banco_migracao
    migrar("head")
    with admin.begin() as db:
        db.execute(text("DROP FUNCTION public.whatsapp_envio_resolvido(uuid, uuid)"))

    resultado = _rodar_worker(_url_asyncpg(app.url))
    saida = resultado.stdout + resultado.stderr

    assert resultado.returncode == 2, saida
    assert "funcao:whatsapp_envio_resolvido" in saida
    _afirmar_log_sanitizado(saida)


def test_whatsapp_worker_sem_banco_sai_com_codigo_proprio(banco_migracao):
    _, app, _ = banco_migracao  # o banco existe, mas a porta abaixo não atende
    url = _url_asyncpg(app.url.set(host="127.0.0.1", port=_porta_livre()))

    resultado = _rodar_worker(url)
    saida = resultado.stdout + resultado.stderr

    assert resultado.returncode == 3, saida
    assert "worker_banco_indisponivel" in saida
    _afirmar_log_sanitizado(saida)


def test_whatsapp_worker_sem_emissor_sai_com_codigo_proprio(app_engine):
    env = _ambiente_filho(app_engine.url.render_as_string(hide_password=False))
    env["WHATSAPP_TOKEN"] = ""

    resultado = subprocess.run(
        [sys.executable, "-m", "app.whatsapp_worker"],
        cwd=BACKEND, env=env, capture_output=True, text=True, timeout=60,
    )
    saida = resultado.stdout + resultado.stderr

    assert resultado.returncode == 4, saida
    assert "worker_emissor_nao_configurado" in saida
    _afirmar_log_sanitizado(saida)


# ─── retomada com schema compatível ─────────────────────────────────────────


@pytest_asyncio.fixture
async def confirmacao(admin_engine, usuario):
    tenant, conta, telefone = usuario["tenant_id"], uuid4(), "5511987654321"
    async with admin_engine.begin() as db:
        await db.execute(text(
            "INSERT INTO contas (id, tenant_id, nome, tipo) "
            "VALUES (:id, :tenant, 'Teste runtime', 'corrente')"
        ), {"id": conta, "tenant": tenant})
        await db.execute(text(
            "INSERT INTO canais_whatsapp (tenant_id, conta_padrao_id, telefone) "
            "VALUES (:tenant, :conta, :telefone)"
        ), {"tenant": tenant, "conta": conta, "telefone": telefone})
        await db.execute(text(
            "INSERT INTO conversas_bot (tenant_id, telefone, estado, intencao, expira_em, updated_at) "
            "VALUES (:tenant, :telefone, 'aguardando_confirmacao', CAST(:intencao AS jsonb), "
            "now() + interval '15 minutes', date_trunc('second', now()) - interval '1 second')"
        ), {
            "tenant": tenant, "telefone": telefone,
            "intencao": json.dumps({
                "tipo": "despesa", "valor": "50.00", "descricao": "mercado",
                "data": "2026-11-21", "categoria": None,
            }),
        })
    return telefone


def _extrator_inesperado():
    pytest.fail("Confirmar uma intenção válida não exige extrator")


async def _contagens(admin_engine, message_id):
    async with admin_engine.connect() as db:
        estados = (await db.execute(text(
            "SELECT i.estado AS inbox, o.estado AS outbox "
            "FROM whatsapp_inbox i LEFT JOIN whatsapp_outbox o ON o.inbox_id = i.id "
            "WHERE i.message_id = :id"
        ), {"id": message_id})).one()
        lancamentos = await db.scalar(text("SELECT count(*) FROM transacoes"))
    return estados, lancamentos


async def _rodar_worker_ate(fabrica, emissor, condicao, *, timeout=10.0):
    """Roda o laço real até `condicao()` ficar verdadeira; devolve o tempo de parada."""
    parar = asyncio.Event()
    tarefa = asyncio.create_task(
        executar_worker(
            fabrica,
            criar_extrator=_extrator_inesperado,
            emissor=emissor,
            politicas=politicas_de_settings(),
            parar=parar,
            politica_runtime=PoliticaRuntime(poll_segundos=0.05, dreno_segundos=2.0),
            origem_configurada="123456",
        )
    )
    try:
        async with asyncio.timeout(timeout):
            while not await condicao():
                assert not tarefa.done(), "o worker terminou antes da hora"
                await asyncio.sleep(0.05)
    finally:
        parar.set()
    inicio = time.monotonic()
    await asyncio.wait_for(tarefa, timeout=5)
    return time.monotonic() - inicio


async def test_whatsapp_worker_retoma_backlog_e_fecha(app_engine, admin_engine, confirmacao):
    fabrica = async_sessionmaker(app_engine)
    agora = datetime.now(timezone.utc).replace(microsecond=0)
    message_id = "wamid.runtime-retomada"
    evento = EventoWhatsapp("123456", confirmacao, message_id, "text", "sim", agora)
    async with fabrica.begin() as db:
        assert not await admitir_lote(db, [evento], relogio=lambda: agora)

    estados, lancamentos = await _contagens(admin_engine, message_id)
    assert (estados.inbox, estados.outbox, lancamentos) == ("pendente", None, 0)

    emissor = EmissorFake()

    async def concluido():
        estados, _ = await _contagens(admin_engine, message_id)
        return (estados.inbox, estados.outbox) == ("concluida", "aceita")

    duracao = await _rodar_worker_ate(fabrica, emissor, concluido)

    assert duracao < 5  # parada e dreno limitados
    estados, lancamentos = await _contagens(admin_engine, message_id)
    assert (estados.inbox, estados.outbox, lancamentos) == ("concluida", "aceita", 1)
    assert len(emissor.enviados) == 1

    # Reinício sobre o mesmo banco: nada é refeito.
    passadas = 0

    async def duas_passadas():
        nonlocal passadas
        passadas += 1
        return passadas > 6

    await _rodar_worker_ate(fabrica, emissor, duas_passadas)
    estados, lancamentos = await _contagens(admin_engine, message_id)
    assert (estados.inbox, estados.outbox, lancamentos) == ("concluida", "aceita", 1)
    assert len(emissor.enviados) == 1


# ─── servidor HTTP empacotado ───────────────────────────────────────────────


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _comando_do_dockerfile(porta: int) -> list[str]:
    """O CMD efetivo da imagem, trocando só bind e porta."""
    linhas = (BACKEND / "Dockerfile").read_text(encoding="utf-8").splitlines()
    cmd = json.loads(next(ln[3:].strip() for ln in linhas if ln.startswith("CMD [")))
    assert cmd[0] == "uvicorn"
    assert "--no-access-log" in cmd
    assert "--reload" not in cmd
    cmd[cmd.index("--host") + 1] = "127.0.0.1"
    cmd[cmd.index("--port") + 1] = str(porta)
    return [sys.executable, "-m", *cmd]


def _get(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read().decode()


def test_whatsapp_challenge_sem_token_no_access_log(app_engine):
    porta = _porta_livre()
    env = _ambiente_filho(
        app_engine.url.render_as_string(hide_password=False),
        WHATSAPP_VERIFY_TOKEN=TOKEN_VERIFICACAO,
    )
    servidor = subprocess.Popen(
        _comando_do_dockerfile(porta),
        cwd=BACKEND, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{porta}/api/v1/whatsapp/webhook"
    try:
        limite = time.monotonic() + 30
        while True:
            assert servidor.poll() is None, "o servidor terminou na partida"
            try:
                valido = _get(
                    f"{base}?hub.mode=subscribe&hub.verify_token={TOKEN_VERIFICACAO}&hub.challenge=98765"
                )
                break
            except (urllib.error.URLError, ConnectionError):
                assert time.monotonic() < limite, "o servidor não subiu em 30 s"
                time.sleep(0.2)
        invalido = _get(f"{base}?hub.mode=subscribe&hub.verify_token=errado&hub.challenge=1")
    finally:
        servidor.terminate()
        try:
            saida, _ = servidor.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            servidor.kill()
            saida, _ = servidor.communicate()

    assert valido == (200, "98765")
    assert invalido[0] == 403
    assert "startup complete" in saida  # o log existe: a ausência abaixo não é vácuo
    assert TOKEN_VERIFICACAO not in saida
    assert "hub.verify_token" not in saida
    assert "/api/v1/whatsapp/webhook" not in saida
