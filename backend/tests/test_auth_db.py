"""Testes das funções SECURITY DEFINER de auth (login/signup pré-tenant).

Login e signup acontecem ANTES de existir contexto de tenant (o GUC
`app.current_tenant` ainda não está setado). Como a tabela `usuarios` tem RLS
fail-closed, o role `financas_app` não enxerga nenhum usuário sem tenant. Estas
funções `SECURITY DEFINER` (owned pelo dono do banco) são o caminho privilegiado
e cirúrgico para esse bootstrap.
"""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


async def test_busca_usuario_por_email_sem_tenant_setado(admin_engine, app_engine):
    """A função acha o usuário por email mesmo sem GUC setado (login é
    pré-contexto de tenant). Sem ela, RLS esconderia o usuário do role app."""
    tid = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'T')"), {"t": tid}
        )
        await c.execute(
            text(
                "INSERT INTO usuarios (tenant_id, email, senha_hash, nome) "
                "VALUES (:t, 'joao@ex.com', 'hash-bcrypt', 'Joao')"
            ),
            {"t": tid},
        )
    async with app_engine.connect() as c:
        res = await c.execute(
            text(
                "SELECT id, tenant_id, email, senha_hash, papel, ativo "
                "FROM auth_buscar_usuario_por_email('joao@ex.com')"
            )
        )
        linha = res.fetchone()
    assert linha is not None
    assert linha.tenant_id == tid
    assert linha.senha_hash == "hash-bcrypt"
    assert linha.ativo is True


async def test_busca_usuario_inexistente_retorna_vazio(app_engine):
    """Email que não existe -> nenhuma linha (sem erro)."""
    async with app_engine.connect() as c:
        res = await c.execute(
            text(
                "SELECT id FROM auth_buscar_usuario_por_email('naoexiste@ex.com')"
            )
        )
        assert res.fetchone() is None


async def test_signup_cria_tenant_e_usuario_sem_contexto(app_engine):
    """auth_criar_tenant_e_usuario cria tenant + usuario dono atomicamente, sem
    GUC setado, e devolve os ids. O usuário fica visível ao setar o GUC no
    tenant retornado."""
    async with app_engine.begin() as c:
        res = await c.execute(
            text(
                "SELECT usuario_id, tenant_id FROM auth_criar_tenant_e_usuario("
                "'novo@ex.com', 'hash-bcrypt', 'Novo', 'Workspace do Novo')"
            )
        )
        row = res.fetchone()
    assert row.usuario_id is not None
    assert row.tenant_id is not None

    async with app_engine.connect() as c:
        await c.execute(text(f"SET app.current_tenant = '{row.tenant_id}'"))
        r2 = await c.execute(
            text("SELECT email, papel FROM usuarios WHERE id = :uid"),
            {"uid": row.usuario_id},
        )
        u = r2.fetchone()
    assert u.email == "novo@ex.com"
    assert u.papel == "dono"


async def test_signup_email_duplicado_falha(admin_engine, app_engine):
    """Email é UNIQUE global -> signup com email já usado levanta
    IntegrityError (a app traduz para 409) e não cria tenant órfão."""
    tid = uuid.uuid4()
    async with admin_engine.begin() as c:
        await c.execute(
            text("INSERT INTO tenants (id, nome) VALUES (:t, 'T')"), {"t": tid}
        )
        await c.execute(
            text(
                "INSERT INTO usuarios (tenant_id, email, senha_hash, nome) "
                "VALUES (:t, 'existe@ex.com', 'h', 'Existente')"
            ),
            {"t": tid},
        )
    with pytest.raises(IntegrityError):
        async with app_engine.begin() as c:
            await c.execute(
                text(
                    "SELECT usuario_id FROM auth_criar_tenant_e_usuario("
                    "'existe@ex.com', 'h', 'Duplicado', 'Workspace Dup')"
                )
            )
