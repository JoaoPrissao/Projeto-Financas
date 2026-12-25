"""Verifica grants e endurecimento das funções SQL de envio e limpeza do WhatsApp 2b."""

import pytest
from sqlalchemy import bindparam, text
from sqlalchemy.exc import DBAPIError

FUNCOES_ENVIO_E_LIMPEZA = [
    ("whatsapp_validar_envio", "uuid, uuid, timestamptz"),
    ("whatsapp_resolver_envio", "uuid, uuid, text, text, timestamptz, integer, timestamptz"),
    ("whatsapp_recuperar_envios", "timestamptz, integer"),
    ("whatsapp_limpar_marcas", "timestamptz, integer, integer, integer"),
    ("whatsapp_envio_resolvido", "uuid, uuid"),
]


def test_whatsapp_grants_funcoes_envio_e_limpeza(banco_migracao):
    admin, app, migrar = banco_migracao
    migrar("head")

    nomes = [nome for nome, _ in FUNCOES_ENVIO_E_LIMPEZA]
    consulta_funcoes = text(
        "SELECT p.proname, p.prosecdef, p.proconfig, p.proacl IS NOT NULL, "
        "NOT EXISTS (SELECT 1 FROM aclexplode(p.proacl) acl WHERE acl.grantee = 0) "
        "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname = 'public' AND p.proname IN :nomes"
    ).bindparams(bindparam("nomes", expanding=True))

    with admin.connect() as db:
        rows = db.execute(consulta_funcoes, {"nomes": nomes}).all()
        assert len(rows) == 5
        assert {row[0] for row in rows} == set(nomes)
        assert all(
            row[1] is True
            and row[2] == ["search_path=pg_catalog, pg_temp"]
            and row[3] is True
            and row[4] is True
            for row in rows
        )

    with app.connect() as db:
        for nome, tipos in FUNCOES_ENVIO_E_LIMPEZA:
            assert db.scalar(
                text("SELECT has_function_privilege(:assinatura, 'EXECUTE')"),
                {"assinatura": f"public.{nome}({tipos})"},
            ) is True
        assert db.scalar(text("SELECT public.whatsapp_limpar_marcas(NULL, 691200, 500, 60)")) == 0
        assert db.scalar(text("SELECT public.whatsapp_recuperar_envios(NULL, 100)")) == 0

    with app.connect() as db, pytest.raises(DBAPIError) as erro:
        db.execute(text("SELECT count(*) FROM public.whatsapp_outbox"))
    assert erro.value.orig.pgcode == "42501"
