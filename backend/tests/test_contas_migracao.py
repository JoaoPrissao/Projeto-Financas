"""Migração b2c4e6a8d0f1: nome de conta único por tenant (CORE-01)."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def _tenant(db, tenant):
    db.execute(text("INSERT INTO tenants (id, nome) VALUES (:id, 'Teste')"), {"id": tenant})


def _conta(db, tenant, nome, dia=1):
    conta = uuid4()
    db.execute(text(
        "INSERT INTO contas (id, tenant_id, nome, tipo, created_at, updated_at) "
        "VALUES (:id, :tenant, :nome, 'corrente', :criada, :criada)"
    ), {
        "id": conta, "tenant": tenant, "nome": nome,
        "criada": datetime(2026, 1, dia, 12, tzinfo=timezone.utc),
    })
    return conta


def test_contas_migracao_renomeia_homonimos_e_preserva_o_mais_antigo(banco_migracao):
    admin, _app, migrar = banco_migracao
    migrar("2a810b4de073")
    tenant_a, tenant_b = uuid4(), uuid4()
    with admin.begin() as db:
        _tenant(db, tenant_a)
        _tenant(db, tenant_b)
        antiga = _conta(db, tenant_a, "Nubank", dia=1)
        meio = _conta(db, tenant_a, "nubank ", dia=2)
        nova = _conta(db, tenant_a, "NUBANK", dia=3)
        itau = _conta(db, tenant_a, "Itaú", dia=4)
        de_b = _conta(db, tenant_b, "Nubank", dia=5)
        transacao = uuid4()
        db.execute(text(
            "INSERT INTO transacoes (id, tenant_id, conta_id, tipo, sentido, valor, "
            "descricao, data) VALUES (:id, :tenant, :conta, 'despesa', 'saida', 10, "
            "'Teste', '2026-01-10')"
        ), {"id": transacao, "tenant": tenant_a, "conta": meio})

    migrar("head")

    with admin.connect() as db:
        nomes = dict(db.execute(text("SELECT id, nome FROM contas")).all())
        assert len(nomes) == 5
        assert nomes[antiga] == "Nubank"
        assert nomes[meio] == f"nubank ({str(meio)[:8]})"
        assert nomes[nova] == f"NUBANK ({str(nova)[:8]})"
        assert nomes[itau] == "Itaú"
        assert nomes[de_b] == "Nubank"
        assert db.scalar(
            text("SELECT conta_id FROM transacoes WHERE id = :id"), {"id": transacao}
        ) == meio


def test_contas_migracao_indice_barra_homonimo_no_mesmo_tenant(banco_migracao):
    admin, _app, migrar = banco_migracao
    migrar("head")
    tenant_a, tenant_c = uuid4(), uuid4()
    with admin.begin() as db:
        _tenant(db, tenant_a)
        _tenant(db, tenant_c)
        _conta(db, tenant_a, "Nubank")

    with pytest.raises(IntegrityError) as erro, admin.begin() as db:
        _conta(db, tenant_a, "  nubank")
    assert "uq_contas_tenant_nome" in str(erro.value.orig)

    with admin.begin() as db:
        _conta(db, tenant_c, "Nubank")
