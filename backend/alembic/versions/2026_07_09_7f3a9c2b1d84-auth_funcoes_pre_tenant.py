"""auth: funcoes SECURITY DEFINER pre-tenant (Fase 3)

Revision ID: 7f3a9c2b1d84
Revises: 3389a6607668
Create Date: 2026-07-09 23:10:00.000000-03:00

Login e signup acontecem ANTES de existir contexto de tenant (o GUC
`app.current_tenant` ainda nao esta setado). Como `usuarios`/`tenants` tem RLS
fail-closed, o role restrito `financas_app` nao enxerga nada sem tenant. Estas
funcoes `SECURITY DEFINER` (owned pelo dono do banco, que bypassa RLS) sao o
caminho privilegiado e cirurgico para esse bootstrap.

Blindagem obrigatoria (SECURITY DEFINER de superuser):
- `SET search_path = pg_catalog, public` fixo -> evita search_path injection.
- `REVOKE ALL FROM PUBLIC` + `GRANT EXECUTE TO financas_app` -> so a app chama.
- Sem SQL dinamico; corpo minimo.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "7f3a9c2b1d84"
down_revision: Union[str, None] = "3389a6607668"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Login: busca usuario por email (pre-tenant) ──────────────
    op.execute(
        """
        CREATE OR REPLACE FUNCTION auth_buscar_usuario_por_email(p_email text)
        RETURNS TABLE (
            id uuid,
            tenant_id uuid,
            email text,
            senha_hash text,
            nome text,
            papel text,
            ativo boolean
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
            SELECT id, tenant_id, email::text, senha_hash::text,
                   nome::text, papel::text, ativo
            FROM public.usuarios
            WHERE email = p_email;
        $fn$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION auth_buscar_usuario_por_email(text) "
        "FROM PUBLIC;"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION auth_buscar_usuario_por_email(text) "
        "TO financas_app;"
    )

    # ── Signup: cria tenant + usuario dono, atomico (pre-tenant) ──
    # O UNIQUE em usuarios.email garante que email duplicado levante
    # unique_violation (a app traduz para 409). O tenant so persiste se o
    # usuario tambem persistir (mesma transacao da funcao).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION auth_criar_tenant_e_usuario(
            p_email text,
            p_senha_hash text,
            p_nome text,
            p_nome_tenant text
        )
        RETURNS TABLE (usuario_id uuid, tenant_id uuid)
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
        DECLARE
            v_tenant_id uuid;
            v_usuario_id uuid;
        BEGIN
            INSERT INTO public.tenants (nome)
            VALUES (p_nome_tenant)
            RETURNING id INTO v_tenant_id;

            INSERT INTO public.usuarios (tenant_id, email, senha_hash, nome, papel)
            VALUES (v_tenant_id, p_email, p_senha_hash, p_nome, 'dono')
            RETURNING id INTO v_usuario_id;

            RETURN QUERY SELECT v_usuario_id, v_tenant_id;
        END;
        $fn$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION auth_criar_tenant_e_usuario"
        "(text, text, text, text) FROM PUBLIC;"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION auth_criar_tenant_e_usuario"
        "(text, text, text, text) TO financas_app;"
    )


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS auth_criar_tenant_e_usuario"
        "(text, text, text, text);"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS auth_buscar_usuario_por_email(text);"
    )
