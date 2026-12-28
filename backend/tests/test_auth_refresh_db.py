"""Testes da tabela de refresh revogados e das funções SECURITY DEFINER (AUTH-01/D1).

A tabela é global (só jti e expiração) e o role `financas_app` não a acessa
direto: só pelas funções `auth_revogar_refresh` e `auth_refresh_revogado`.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

FUNCOES = ("auth_revogar_refresh", "auth_refresh_revogado")


async def _revogar(engine, jti):
    expira_em = datetime.now(timezone.utc) + timedelta(days=1)
    async with engine.begin() as c:
        await c.execute(
            text("SELECT auth_revogar_refresh(:j, :e)"),
            {"j": jti, "e": expira_em},
        )


async def _revogado(engine, jti):
    async with engine.connect() as c:
        return await c.scalar(
            text("SELECT auth_refresh_revogado(:j)"), {"j": jti}
        )


async def _contar(admin_engine, jti):
    async with admin_engine.connect() as c:
        return await c.scalar(
            text("SELECT count(*) FROM refresh_tokens_revogados WHERE jti = :j"),
            {"j": jti},
        )


async def test_revogar_e_consultar_pelo_role_app(app_engine):
    jti = uuid.uuid4()
    assert await _revogado(app_engine, jti) is False
    await _revogar(app_engine, jti)
    assert await _revogado(app_engine, jti) is True


async def test_revogar_duas_vezes_nao_falha(admin_engine, app_engine):
    jti = uuid.uuid4()
    await _revogar(app_engine, jti)
    await _revogar(app_engine, jti)
    assert await _contar(admin_engine, jti) == 1


async def test_revogar_limpa_expiradas(admin_engine, app_engine):
    velho, novo = uuid.uuid4(), uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO refresh_tokens_revogados (jti, expira_em) "
                "VALUES (:j, now() - interval '1 minute')"
            ),
            {"j": velho},
        )
    await _revogar(app_engine, novo)
    assert await _contar(admin_engine, velho) == 0
    assert await _contar(admin_engine, novo) == 1


async def test_role_app_nao_acessa_tabela_direto(app_engine):
    async with app_engine.connect() as c:
        with pytest.raises(DBAPIError, match="permission denied"):
            await c.execute(text("SELECT * FROM refresh_tokens_revogados"))
    async with app_engine.connect() as c:
        with pytest.raises(DBAPIError, match="permission denied"):
            await c.execute(
                text(
                    "INSERT INTO refresh_tokens_revogados (jti, expira_em) "
                    "VALUES (:j, now() + interval '1 day')"
                ),
                {"j": uuid.uuid4()},
            )


async def test_funcoes_blindadas(admin_engine, app_engine):
    async with admin_engine.connect() as c:
        linhas = (
            await c.execute(
                text(
                    "SELECT p.proname, p.prosecdef, p.proconfig, "
                    "NOT EXISTS (SELECT 1 FROM aclexplode(p.proacl) acl "
                    "WHERE acl.grantee = 0) AS sem_public "
                    "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                    "WHERE n.nspname = 'public' AND p.proname = ANY(:nomes)"
                ),
                {"nomes": list(FUNCOES)},
            )
        ).all()
    assert {linha.proname for linha in linhas} == set(FUNCOES)
    for linha in linhas:
        assert linha.prosecdef is True
        assert linha.proconfig == ["search_path=pg_catalog, pg_temp"]
        assert linha.sem_public is True

    async with app_engine.connect() as c:
        for privilegio in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            assert not await c.scalar(
                text("SELECT has_table_privilege('public.refresh_tokens_revogados', :p)"),
                {"p": privilegio},
            )
