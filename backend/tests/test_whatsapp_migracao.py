"""Exercita a cadeia do Alembic com base vazia e com dados do 2a."""

import json
from dataclasses import asdict
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.whatsapp_worker import PoliticaAdmissao


def _admitir(app, telefone, message_id):
    eventos = [{
        "origem": "123456", "telefone": telefone, "message_id": message_id,
        "tipo": "text", "texto": "sim", "enviada_em": datetime.now(timezone.utc).isoformat(),
    }]
    with app.begin() as db:
        return db.scalar(text(
            "SELECT public.whatsapp_admitir("
            "CAST(:eventos AS jsonb), NULL, CAST(:politica AS jsonb))"
        ), {
            "eventos": json.dumps(eventos),
            "politica": json.dumps(asdict(PoliticaAdmissao())),
        })


def test_whatsapp_upgrade_f7_preserva_legado(banco_migracao):
    admin, app, migrar = banco_migracao
    migrar("f7a3c9e1b2d5")
    tenant, conta = uuid4(), uuid4()
    telefone = "5511998899010"
    message_id = "wamid.legada"
    recebida_em = datetime(2026, 7, 21, 12, tzinfo=timezone.utc)
    dados = {"tenant": tenant, "conta": conta, "telefone": telefone}
    with admin.begin() as db:
        db.execute(text("INSERT INTO tenants (id, nome) VALUES (:tenant, 'Teste')"), dados)
        db.execute(text(
            "INSERT INTO contas (id, tenant_id, nome, tipo) "
            "VALUES (:conta, :tenant, 'Principal', 'corrente')"
        ), dados)
        db.execute(text(
            "INSERT INTO canais_whatsapp (tenant_id, conta_padrao_id, telefone) "
            "VALUES (:tenant, :conta, :telefone)"
        ), dados)
        db.execute(text(
            "INSERT INTO conversas_bot (tenant_id, telefone, estado, intencao, expira_em) "
            "VALUES (:tenant, :telefone, 'aguardando_confirmacao', "
            "CAST(:intencao AS jsonb), now() + interval '15 minutes')"
        ), {**dados, "intencao": '{"tipo":"despesa","valor":"10.00"}'})
        db.execute(text(
            "INSERT INTO mensagens_whatsapp_processadas (message_id, recebida_em) VALUES (:id, :hora)"
        ), {"id": message_id, "hora": recebida_em})

    migrar("head")
    with admin.connect() as db:
        assert db.scalar(text(
            "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'mensagens_whatsapp_processadas' AND column_name = 'remetente_id')"
        )), "A marca legada deve coexistir com a FK de guarda da fila"
    assert _admitir(app, telefone, message_id) is False
    with admin.connect() as db:
        marca = db.execute(text(
            "SELECT message_id, recebida_em, remetente_id FROM mensagens_whatsapp_processadas"
        )).one()
        assert tuple(marca) == (message_id, recebida_em, None)
        assert db.scalar(text("SELECT count(*) FROM whatsapp_inbox")) == 0
        assert db.scalar(text("SELECT geracao FROM canais_whatsapp")) is not None
        assert db.scalar(text(
            "SELECT estado FROM conversas_bot WHERE expira_em > now()"
        )) == "aguardando_confirmacao"


def test_whatsapp_upgrade_limpo_e_grants(banco_migracao):
    admin, app, migrar = banco_migracao
    migrar("head")
    with admin.connect() as db:
        assert db.scalar(text("SELECT version_num FROM alembic_version")) == "2a810b4de073"
        rows = db.execute(text(
            "SELECT p.proconfig, "
            "NOT EXISTS (SELECT 1 FROM aclexplode(p.proacl) acl WHERE acl.grantee = 0) "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'public' AND p.proname IN ("
            "'whatsapp_admitir', 'whatsapp_claim_inbox', 'whatsapp_validar_inbox', "
            "'whatsapp_concluir_inbox', 'whatsapp_inbox_concluida', 'whatsapp_reagendar_inbox', "
            "'whatsapp_iniciar_envio', 'whatsapp_aceitar_envio') AND p.prosecdef"
        )).all()
        assert len(rows) == 8
        assert all(row[0] == ["search_path=pg_catalog, pg_temp"] and row[1] for row in rows)

    with app.connect() as db:
        papel = db.execute(text(
            "SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        )).one()
        assert tuple(papel) == ("financas_app", False, False)
        assert db.scalar(text("SELECT row_security_active('public.transacoes')")) is True
        assert db.scalar(text("SELECT row_security_active('public.conversas_bot')")) is True
        for tabela in (
            "whatsapp_remetentes", "whatsapp_inbox", "whatsapp_outbox",
            "mensagens_whatsapp_processadas",
        ):
            for privilegio in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                assert not db.scalar(text(
                    "SELECT has_table_privilege(:tabela, :privilegio)"
                ), {"tabela": f"public.{tabela}", "privilegio": privilegio})
        assert db.scalar(text(
            "SELECT has_function_privilege("
            "'public.whatsapp_admitir(jsonb,timestamptz,jsonb)', 'EXECUTE')"
        )) is True
    with app.connect() as db, pytest.raises(DBAPIError) as erro:
        db.execute(text("SELECT * FROM public.whatsapp_outbox"))
    assert erro.value.orig.pgcode == "42501"
    assert _admitir(app, "5511998899010", "wamid.';--") is False
    with admin.connect() as db:
        assert db.scalar(text("SELECT message_id FROM mensagens_whatsapp_processadas")) == "wamid.';--"
