"""Testes das CHECK constraints (o banco recusa dado inválido)."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


async def _cria_tenant_e_conta(admin_engine, tipo, **campos_cartao):
    tid = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:id, 'T')"),
            {"id": tid},
        )
    return tid


async def test_conta_corrente_nao_aceita_campos_de_cartao(admin_engine):
    tid = await _cria_tenant_e_conta(admin_engine, "corrente")
    with pytest.raises(IntegrityError):
        async with admin_engine.begin() as c:
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo, limite) "
                    "VALUES (:t, 'C', 'corrente', 1000)"
                ),
                {"t": tid},
            )


async def test_cartao_exige_campos_de_cartao(admin_engine):
    tid = await _cria_tenant_e_conta(admin_engine, "cartao_credito")
    with pytest.raises(IntegrityError):
        async with admin_engine.begin() as c:
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'Cartão', 'cartao_credito')"
                ),
                {"t": tid},
            )


async def test_transacao_valor_deve_ser_positivo(admin_engine):
    tid = await _cria_tenant_e_conta(admin_engine, "corrente")
    async with admin_engine.begin() as c:
        cid = (
            await c.execute(
                text(
                    "INSERT INTO contas (tenant_id, nome, tipo) "
                    "VALUES (:t, 'C', 'corrente') RETURNING id"
                ),
                {"t": tid},
            )
        ).scalar()
    with pytest.raises(IntegrityError):
        async with admin_engine.begin() as c:
            await c.execute(
                text(
                    "INSERT INTO transacoes "
                    "(tenant_id, conta_id, tipo, sentido, valor, data, descricao)"
                    " VALUES (:t, :c, 'despesa', 'saida', -5, '2026-07-01', 'x')"
                ),
                {"t": tid, "c": cid},
            )
