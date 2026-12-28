"""Testes de limites de corpo, lote e campos do webhook durável WhatsApp (2b)."""

import json
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1 import whatsapp_webhook
from app.core.config import settings
from app.core.database import get_db
from app.whatsapp_metricas import metricas
from tests.test_whatsapp_webhook_duravel import (
    assinar,
    contagens,
    enviar,
    payload_msg,
)


def lote(mensagens: list[dict], *, origem: str = "123456") -> dict:
    return {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": origem},
                            "messages": mensagens,
                        }
                    }
                ]
            }
        ]
    }


def msg(
    message_id,
    telefone="5511998899001",
    texto="sim",
    timestamp=None,
    tipo="text",
) -> dict:
    return payload_msg(
        message_id,
        telefone,
        tipo=tipo,
        texto=texto,
        timestamp=timestamp,
    )["entry"][0]["changes"][0]["value"]["messages"][0]


async def _enviar_em_pedacos(
    factory,
    raw: bytes,
    *,
    assinatura: str | None = "auto",
    tamanho_pedaco: int = 64 * 1024,
):
    async def _sessao():
        async with factory() as db:
            yield db

    app = FastAPI()
    app.post("/api/v1/whatsapp/webhook")(whatsapp_webhook.receber_webhook_duravel)
    app.dependency_overrides[get_db] = _sessao

    headers: dict[str, str] = {}
    if assinatura == "auto":
        headers["X-Hub-Signature-256"] = assinar(raw)
    elif assinatura is not None:
        headers["X-Hub-Signature-256"] = assinatura

    async def gerador():
        for inicio in range(0, len(raw), tamanho_pedaco):
            yield raw[inicio : inicio + tamanho_pedaco]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http:
        return await http.post(
            "/api/v1/whatsapp/webhook", content=gerador(), headers=headers
        )


async def test_whatsapp_limites_de_corpo(app_engine, admin_engine):
    factory = async_sessionmaker(app_engine)
    maximo = settings.WHATSAPP_2B_MAX_CORPO_BYTES

    raw_exato = b'{"entry": []}'.ljust(maximo, b" ")
    assert len(raw_exato) == maximo
    raw_acima = b'{"entry": []}'.ljust(maximo + 1, b" ")
    assert len(raw_acima) == maximo + 1

    # Corpo exatamente no limite -> 200; 1 byte acima -> 413
    resp = await enviar(factory, raw_exato)
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (0, 0)

    resp = await enviar(factory, raw_acima)
    assert resp.status_code == 413
    assert await contagens(admin_engine) == (0, 0)

    # Sem Content-Length (streaming em pedaços de 64 KiB): MAX -> 200, MAX + 1 -> 413
    resp = await _enviar_em_pedacos(factory, raw_exato, assinatura=assinar(raw_exato))
    assert resp.status_code == 200
    assert "content-length" not in resp.request.headers
    assert await contagens(admin_engine) == (0, 0)

    resp = await _enviar_em_pedacos(factory, raw_acima, assinatura=assinar(raw_acima))
    assert resp.status_code == 413
    assert "content-length" not in resp.request.headers
    assert await contagens(admin_engine) == (0, 0)

    # Oversize sem assinatura -> 413 (limite aplicado antes do HMAC)
    resp = await enviar(factory, raw_acima, assinatura=None)
    assert resp.status_code == 413
    assert await contagens(admin_engine) == (0, 0)


async def test_whatsapp_limites_de_lote(app_engine, admin_engine):
    factory = async_sessionmaker(app_engine)
    max_candidatos = settings.WHATSAPP_2B_MAX_CANDIDATOS

    mensagens_limite = [
        msg(f"wamid.lote-{i}", telefone=f"55119988{i:05d}")
        for i in range(max_candidatos)
    ]
    resp = await enviar(factory, lote(mensagens_limite))
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (max_candidatos, max_candidatos)

    mensagens_acima = [
        msg(f"wamid.lote101-{i}", telefone=f"55119989{i:05d}")
        for i in range(max_candidatos + 1)
    ]
    resp = await enviar(factory, lote(mensagens_acima))
    assert resp.status_code == 413
    assert await contagens(admin_engine) == (max_candidatos, max_candidatos)

    # Candidatos contam antes da validação de origem
    mensagens_origem_divergente = [
        msg(f"wamid.lote101-orig-{i}", telefone=f"55119990{i:05d}")
        for i in range(max_candidatos + 1)
    ]
    resp = await enviar(
        factory, lote(mensagens_origem_divergente, origem="999999")
    )
    assert resp.status_code == 413
    assert await contagens(admin_engine) == (max_candidatos, max_candidatos)


async def test_whatsapp_limites_de_campos(app_engine, admin_engine):
    factory = async_sessionmaker(app_engine)
    seq = 0
    total = 0

    def prox_tel() -> str:
        nonlocal seq
        seq += 1
        return f"55119977{seq:05d}"

    # --- Bloco 1: ID ---
    metricas.zerar()
    resp = await enviar(factory, lote([msg("w" * 512, telefone=prox_tel())]))
    assert resp.status_code == 200
    total += 1
    assert await contagens(admin_engine) == (total, total)
    assert metricas.snapshot()["admissao_descartados"] == 0

    ids_invalidos = [
        "w" * 513,
        "wamid. x",
        "wamid.\tx",
        "wamidé",
        "",
        "wamid.\x7f",
    ]
    for id_invalido in ids_invalidos:
        resp = await enviar(
            factory, lote([msg(id_invalido, telefone=prox_tel())])
        )
        assert resp.status_code == 200
        assert await contagens(admin_engine) == (total, total)
    assert metricas.snapshot()["admissao_descartados"] == len(ids_invalidos)

    # --- Bloco 2: Texto e type ---
    metricas.zerar()
    resp = await enviar(
        factory,
        lote([msg("wamid.txt-4096", telefone=prox_tel(), texto="a" * 4096)]),
    )
    assert resp.status_code == 200
    total += 1
    assert await contagens(admin_engine) == (total, total)
    assert metricas.snapshot()["admissao_descartados"] == 0

    textos_invalidos = [
        "a" * 4097,
        "   ",
        "\n\t",
        "abc\u0000def",
    ]
    for i, texto_invalido in enumerate(textos_invalidos):
        resp = await enviar(
            factory,
            lote(
                [
                    msg(
                        f"wamid.txt-inv-{i}",
                        telefone=prox_tel(),
                        texto=texto_invalido,
                    )
                ]
            ),
        )
        assert resp.status_code == 200
        assert await contagens(admin_engine) == (total, total)

    # Texto com surrogate solto (\ud800 literal no JSON)
    payload_sur = lote(
        [msg("wamid.txt-surrogate", telefone=prox_tel(), texto="ola__SUR__")]
    )
    raw_sur = json.dumps(payload_sur).encode().replace(b"__SUR__", b"\\ud800")
    resp = await enviar(factory, raw_sur, assinatura=assinar(raw_sur))
    assert resp.status_code == 200
    assert await contagens(admin_engine) == (total, total)

    tipos_invalidos = [
        "Text",
        "te xt",
        "a" * 65,
        "\u0000",
    ]
    for i, tipo_invalido in enumerate(tipos_invalidos):
        resp = await enviar(
            factory,
            lote(
                [
                    msg(
                        f"wamid.tipo-inv-{i}",
                        telefone=prox_tel(),
                        tipo=tipo_invalido,
                        texto=None,
                    )
                ]
            ),
        )
        assert resp.status_code == 200
        assert await contagens(admin_engine) == (total, total)

    assert metricas.snapshot()["admissao_descartados"] == (
        len(textos_invalidos) + 1 + len(tipos_invalidos)
    )

    # --- Bloco 3: Timestamp ---
    metricas.zerar()
    timestamps_invalidos = [
        "abc",
        "-1",
        "1.5",
        "١٢٣",
        "",
        "9" * 13,
    ]
    for i, ts_invalido in enumerate(timestamps_invalidos):
        resp = await enviar(
            factory,
            lote(
                [
                    msg(
                        f"wamid.ts-inv-{i}",
                        telefone=prox_tel(),
                        timestamp=ts_invalido,
                    )
                ]
            ),
        )
        assert resp.status_code == 200
        assert await contagens(admin_engine) == (total, total)
    assert metricas.snapshot()["admissao_descartados"] == len(
        timestamps_invalidos
    )

    agora = datetime.now(timezone.utc)
    timestamps_filtrados_no_banco = [
        str(int((agora + timedelta(seconds=120)).timestamp())),
        str(int((agora - timedelta(days=8)).timestamp())),
    ]
    for i, ts_filtrado in enumerate(timestamps_filtrados_no_banco):
        resp = await enviar(
            factory,
            lote(
                [
                    msg(
                        f"wamid.ts-banco-{i}",
                        telefone=prox_tel(),
                        timestamp=ts_filtrado,
                    )
                ]
            ),
        )
        assert resp.status_code == 200
        assert await contagens(admin_engine) == (total, total)

    timestamps_validos = [
        str(int((agora - timedelta(days=6)).timestamp())),
        str(int((agora + timedelta(seconds=30)).timestamp())),
    ]
    for i, ts_valido in enumerate(timestamps_validos):
        resp = await enviar(
            factory,
            lote(
                [
                    msg(
                        f"wamid.ts-ok-{i}",
                        telefone=prox_tel(),
                        timestamp=ts_valido,
                    )
                ]
            ),
        )
        assert resp.status_code == 200
        total += 1
        assert await contagens(admin_engine) == (total, total)

    # --- Bloco 4: Lote misto não é envenenado ---
    metricas.zerar()
    lote_misto = lote(
        [
            msg("wamid.misto-ok-1", telefone=prox_tel(), texto="primeira valida"),
            msg("wamid.misto-nul", telefone=prox_tel(), texto="texto\u0000ruim"),
            msg("wamid.misto-tipo", telefone=prox_tel(), tipo="Text", texto=None),
            msg("wamid.misto-ok-2", telefone=prox_tel(), texto="segunda valida"),
        ]
    )
    resp = await enviar(factory, lote_misto)
    assert resp.status_code == 200
    total += 2
    assert await contagens(admin_engine) == (total, total)
    assert metricas.snapshot()["admissao_descartados"] == 2


async def _linhas(admin_engine) -> tuple[set[str], set[str]]:
    from sqlalchemy import text

    async with admin_engine.connect() as db:
        inbox = set(
            (await db.execute(text("SELECT message_id FROM whatsapp_inbox")))
            .scalars()
            .all()
        )
        marcas = set(
            (
                await db.execute(
                    text(
                        "SELECT message_id FROM mensagens_whatsapp_processadas"
                    )
                )
            )
            .scalars()
            .all()
        )
    return inbox, marcas


async def test_whatsapp_limites_cota_e_isolamento(
    app_engine, admin_engine, monkeypatch
):
    factory = async_sessionmaker(app_engine)
    monkeypatch.setattr(settings, "WHATSAPP_2B_COTA_POR_JANELA", 2)
    monkeypatch.setattr(settings, "WHATSAPP_2B_ATIVOS_POR_REMETENTE", 1)
    monkeypatch.setattr(settings, "WHATSAPP_2B_MARCAS_POR_REMETENTE", 4)
    monkeypatch.setattr(settings, "WHATSAPP_2B_ATIVOS_GLOBAIS", 3)
    # 6 marcas acumuladas ate o passo 4 + 2 marcas (b2, d1) nos passos 5-6 = 8;
    # com 10 o passo 5 satura ativos globais (nao marcas) e o passo 6 fecha 200.
    monkeypatch.setattr(settings, "WHATSAPP_2B_MARCAS_GLOBAIS", 10)
    monkeypatch.setattr(settings, "WHATSAPP_2B_JANELA_SEGUNDOS", 3600)

    tel_a = "5511998899001"
    tel_b = "5511998899002"
    tel_c = "5511998899003"
    tel_d = "5511998899004"
    tel_e = "5511998899005"

    a1, a2, a3, a4 = (
        "wamid.cota-a1",
        "wamid.cota-a2",
        "wamid.cota-a3",
        "wamid.cota-a4",
    )
    a_excesso = "wamid.cota-a-excesso"
    b1, b2 = "wamid.cota-b1", "wamid.cota-b2"
    c1 = "wamid.cota-c1"
    d1 = "wamid.cota-d1"
    e1 = "wamid.cota-e1"

    # 1. [a1, a2, a3, b1] -> 200; B entra mesmo com A suprimido no mesmo lote
    resp = await enviar(
        factory,
        lote(
            [
                msg(a1, telefone=tel_a),
                msg(a2, telefone=tel_a),
                msg(a3, telefone=tel_a),
                msg(b1, telefone=tel_b),
            ]
        ),
    )
    assert resp.status_code == 200
    assert await _linhas(admin_engine) == ({a1, b1}, {a1, a2, a3, b1})
    assert await contagens(admin_engine) == (2, 4)

    # 2. [a4] -> 200; A chega ao teto de 4 marcas, inbox inalterada
    resp = await enviar(factory, lote([msg(a4, telefone=tel_a)]))
    assert resp.status_code == 200
    assert await _linhas(admin_engine) == ({a1, b1}, {a1, a2, a3, a4, b1})
    assert await contagens(admin_engine) == (2, 5)

    # 3. [a_excesso, c1] -> 503; C e admitido e comitado antes do 503, a_excesso sem marca
    lote_excesso_c1 = lote(
        [msg(a_excesso, telefone=tel_a), msg(c1, telefone=tel_c)]
    )
    resp = await enviar(factory, lote_excesso_c1)
    assert resp.status_code == 503
    estado_p3 = await _linhas(admin_engine)
    assert estado_p3 == ({a1, b1, c1}, {a1, a2, a3, a4, b1, c1})
    assert a_excesso not in estado_p3[1]
    assert await contagens(admin_engine) == (3, 6)

    # 4. Reentrega identica de [a_excesso, c1] -> 503 e estado identico (dedupe de c1)
    resp = await enviar(factory, lote_excesso_c1)
    assert resp.status_code == 503
    assert await _linhas(admin_engine) == estado_p3

    # 5. Saturacao global de ativos (3 = ATIVOS_GLOBAIS): rollback do lote [b2, d1]
    lote_b2_d1 = lote([msg(b2, telefone=tel_b), msg(d1, telefone=tel_d)])
    resp = await enviar(factory, lote_b2_d1)
    assert resp.status_code == 503
    assert await _linhas(admin_engine) == estado_p3

    # 6. Ampliando ATIVOS_GLOBAIS=10, o mesmo lote [b2, d1] passa -> 200
    monkeypatch.setattr(settings, "WHATSAPP_2B_ATIVOS_GLOBAIS", 10)
    resp = await enviar(factory, lote_b2_d1)
    assert resp.status_code == 200
    estado_p6 = await _linhas(admin_engine)
    assert estado_p6 == (
        {a1, b1, c1, d1},
        {a1, a2, a3, a4, b1, c1, b2, d1},
    )
    assert await contagens(admin_engine) == (4, 8)

    # 7. Saturacao global de marcas: teto igual ao total atual -> 503 sem alterar linhas
    _, marcas_atuais = estado_p6
    monkeypatch.setattr(
        settings, "WHATSAPP_2B_MARCAS_GLOBAIS", len(marcas_atuais)
    )
    resp = await enviar(factory, lote([msg(e1, telefone=tel_e)]))
    assert resp.status_code == 503
    assert await _linhas(admin_engine) == estado_p6


async def test_whatsapp_limites_cota_renovacao(
    app_engine, admin_engine, monkeypatch
):
    from app.whatsapp_worker import (
        EventoWhatsapp,
        admitir_lote,
        politicas_de_settings,
    )

    factory = async_sessionmaker(app_engine)
    monkeypatch.setattr(settings, "WHATSAPP_2B_COTA_POR_JANELA", 2)
    monkeypatch.setattr(settings, "WHATSAPP_2B_JANELA_SEGUNDOS", 60)
    monkeypatch.setattr(settings, "WHATSAPP_2B_ATIVOS_POR_REMETENTE", 20)
    monkeypatch.setattr(settings, "WHATSAPP_2B_MARCAS_POR_REMETENTE", 1000)
    politica = politicas_de_settings().admissao

    t0 = datetime.now(timezone.utc)
    tel = "5511998899010"

    def _ev(message_id: str) -> EventoWhatsapp:
        return EventoWhatsapp("123456", tel, message_id, "text", "sim", t0)

    async def _admitir(eventos: list[EventoWhatsapp], instante: datetime) -> bool:
        async with factory.begin() as db:
            return await admitir_lote(
                db, eventos, politica=politica, relogio=lambda: instante
            )

    r1, r2, r3, r4, r5, r6 = (
        "wamid.cota-ren-r1",
        "wamid.cota-ren-r2",
        "wamid.cota-ren-r3",
        "wamid.cota-ren-r4",
        "wamid.cota-ren-r5",
        "wamid.cota-ren-r6",
    )

    # t0: [r1, r2, r3] -> sem reentrega; r3 gasta marca, nao entra na inbox
    assert not await _admitir([_ev(r1), _ev(r2), _ev(r3)], t0)
    inbox, marcas = await _linhas(admin_engine)
    assert inbox == {r1, r2}
    assert marcas == {r1, r2, r3}

    # t0 + 59s: ainda dentro da janela -> r4 suprimida
    assert not await _admitir([_ev(r4)], t0 + timedelta(seconds=59))
    inbox, marcas = await _linhas(admin_engine)
    assert inbox == {r1, r2}
    assert marcas == {r1, r2, r3, r4}

    # t0 + 60s: borda inclusiva da renovacao -> r5 entra
    t_renovado = t0 + timedelta(seconds=60)
    assert not await _admitir([_ev(r5)], t_renovado)
    inbox, marcas = await _linhas(admin_engine)
    assert inbox == {r1, r2, r5}
    assert marcas == {r1, r2, r3, r4, r5}

    # Reenviar r3 em t0 + 60s: dedupe nao admite nem consome cota
    assert not await _admitir([_ev(r3)], t_renovado)
    inbox, marcas = await _linhas(admin_engine)
    assert inbox == {r1, r2, r5}
    assert marcas == {r1, r2, r3, r4, r5}

    # r6 no mesmo instante usa a segunda vaga da janela renovada
    assert not await _admitir([_ev(r6)], t_renovado)
    inbox, marcas = await _linhas(admin_engine)
    assert inbox == {r1, r2, r5, r6}
    assert marcas == {r1, r2, r3, r4, r5, r6}
