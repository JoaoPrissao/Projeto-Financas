"""canais de whatsapp, codigos de pareamento e conversas do bot

Revision ID: d4e1c2b3a5f6
Revises: ab9252316b34
Create Date: 2026-07-16 10:00:00.000000-03:00

Tres tabelas (todas com RLS tenant_isolation, mesmo molde de transacoes) e
duas funcoes SECURITY DEFINER pre-tenant (mesma blindagem das funcoes de auth):
resolver o canal a partir do telefone e consumir um codigo de pareamento.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "d4e1c2b3a5f6"
down_revision: Union[str, None] = "ab9252316b34"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TENANT_EXPR = "NULLIF(current_setting('app.current_tenant', true), '')::uuid"
_TABELAS = ["canais_whatsapp", "codigos_pareamento", "conversas_bot"]


def upgrade() -> None:
    # ─── Tabelas ──────────────────────────────────
    op.execute(
        """
        CREATE TABLE canais_whatsapp (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            telefone varchar(20) NOT NULL UNIQUE,
            conta_padrao_id uuid NOT NULL REFERENCES contas(id) ON DELETE CASCADE,
            ativo boolean NOT NULL DEFAULT true,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        """
    )
    op.execute("CREATE INDEX ix_canais_whatsapp_tenant_id ON canais_whatsapp(tenant_id);")

    op.execute(
        """
        CREATE TABLE codigos_pareamento (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            usuario_id uuid NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            conta_padrao_id uuid NOT NULL REFERENCES contas(id) ON DELETE CASCADE,
            codigo varchar(6) NOT NULL,
            expira_em timestamptz NOT NULL,
            usado_em timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        """
    )
    op.execute("CREATE INDEX ix_codigos_pareamento_tenant_id ON codigos_pareamento(tenant_id);")
    op.execute("CREATE INDEX ix_codigos_pareamento_codigo ON codigos_pareamento(codigo);")

    op.execute(
        """
        CREATE TABLE conversas_bot (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            telefone varchar(20) NOT NULL UNIQUE,
            estado varchar(30) NOT NULL DEFAULT 'sem_pendencia',
            intencao jsonb,
            expira_em timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_conversas_bot_estado
                CHECK (estado IN ('sem_pendencia', 'aguardando_confirmacao'))
        );
        """
    )
    op.execute("CREATE INDEX ix_conversas_bot_tenant_id ON conversas_bot(tenant_id);")

    # ─── Grants p/ o role da aplicacao (tabelas novas nao herdam grant antigo) ──
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON "
        "canais_whatsapp, codigos_pareamento, conversas_bot TO financas_app;"
    )

    # ─── RLS: isolamento por tenant ───────────────
    for tabela in _TABELAS:
        op.execute(f"ALTER TABLE {tabela} ENABLE ROW LEVEL SECURITY;")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {tabela} "
            f"USING (tenant_id = {_TENANT_EXPR}) "
            f"WITH CHECK (tenant_id = {_TENANT_EXPR});"
        )

    # ─── Funcao pre-tenant: resolver canal por telefone ──
    op.execute(
        """
        CREATE OR REPLACE FUNCTION whatsapp_resolver_canal(p_telefone text)
        RETURNS TABLE (tenant_id uuid, conta_padrao_id uuid, ativo boolean)
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
            SELECT tenant_id, conta_padrao_id, ativo
            FROM public.canais_whatsapp
            WHERE telefone = p_telefone;
        $fn$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION whatsapp_resolver_canal(text) FROM PUBLIC;")
    op.execute("GRANT EXECUTE ON FUNCTION whatsapp_resolver_canal(text) TO financas_app;")

    # ─── Funcao pre-tenant: consumir codigo e criar vinculo (atomica) ──
    op.execute(
        """
        CREATE OR REPLACE FUNCTION whatsapp_consumir_codigo(
            p_codigo text, p_telefone text
        )
        RETURNS TABLE (tenant_id uuid)
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
        DECLARE
            v_id uuid;
            v_tenant_id uuid;
            v_conta_id uuid;
        BEGIN
            SELECT c.id, c.tenant_id, c.conta_padrao_id
              INTO v_id, v_tenant_id, v_conta_id
            FROM public.codigos_pareamento c
            WHERE c.codigo = p_codigo
              AND c.usado_em IS NULL
              AND c.expira_em > now()
            ORDER BY c.created_at DESC
            LIMIT 1
            FOR UPDATE;

            IF v_id IS NULL THEN
                RETURN;  -- invalido / expirado / ja usado -> 0 linhas
            END IF;

            UPDATE public.codigos_pareamento
            SET usado_em = now(), updated_at = now()
            WHERE id = v_id;

            INSERT INTO public.canais_whatsapp
                (tenant_id, telefone, conta_padrao_id, ativo)
            VALUES (v_tenant_id, p_telefone, v_conta_id, true)
            ON CONFLICT (telefone) DO UPDATE
                SET tenant_id = EXCLUDED.tenant_id,
                    conta_padrao_id = EXCLUDED.conta_padrao_id,
                    ativo = true,
                    updated_at = now();

            RETURN QUERY SELECT v_tenant_id;
        END;
        $fn$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION whatsapp_consumir_codigo(text, text) FROM PUBLIC;"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION whatsapp_consumir_codigo(text, text) TO financas_app;"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS whatsapp_consumir_codigo(text, text);")
    op.execute("DROP FUNCTION IF EXISTS whatsapp_resolver_canal(text);")
    for tabela in _TABELAS:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {tabela};")
    op.execute("DROP TABLE IF EXISTS conversas_bot;")
    op.execute("DROP TABLE IF EXISTS codigos_pareamento;")
    op.execute("DROP TABLE IF EXISTS canais_whatsapp;")
