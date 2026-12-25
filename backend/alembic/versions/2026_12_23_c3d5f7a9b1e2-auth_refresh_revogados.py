"""Refresh tokens revogados no logout (AUTH-01/D1).

O refresh era stateless e seguia emitindo tokens por até 7 dias depois do
"Sair". Agora o logout grava o `jti` do refresh numa lista de revogados.

- A tabela é global e guarda só o jti e a expiração: sem usuário, sem tenant
  e sem o token, então não há dado de tenant para a RLS proteger (mesmo
  precedente de `mensagens_whatsapp_processadas`). Em compensação, nenhum
  GRANT para `financas_app`: só as duas funções abaixo tocam nela.
- `auth_revogar_refresh` apaga as linhas já expiradas antes de inserir, para
  a tabela não crescer sem precisar de job de limpeza.
- Blindagem das SECURITY DEFINER igual à da migração 2a810b4de073:
  `search_path = pg_catalog, pg_temp`, nomes qualificados com `public.`,
  `REVOKE ALL FROM PUBLIC` e `GRANT EXECUTE` só para `financas_app`.
"""

from alembic import op

revision = "c3d5f7a9b1e2"
down_revision = "b2c4e6a8d0f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE public.refresh_tokens_revogados (
            jti uuid PRIMARY KEY,
            expira_em timestamptz NOT NULL
        )
    """)
    op.execute("""
        CREATE FUNCTION public.auth_revogar_refresh(
            p_jti uuid, p_expira_em timestamptz
        )
        RETURNS void
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $fn$
        BEGIN
            DELETE FROM public.refresh_tokens_revogados WHERE expira_em < pg_catalog.now();
            INSERT INTO public.refresh_tokens_revogados (jti, expira_em)
            VALUES (p_jti, p_expira_em)
            ON CONFLICT (jti) DO NOTHING;
        END;
        $fn$
    """)
    op.execute("""
        CREATE FUNCTION public.auth_refresh_revogado(p_jti uuid)
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, pg_temp
        AS $fn$
            SELECT EXISTS (
                SELECT 1 FROM public.refresh_tokens_revogados WHERE jti = p_jti
            )
        $fn$
    """)
    for assinatura in (
        "public.auth_revogar_refresh(uuid, timestamptz)",
        "public.auth_refresh_revogado(uuid)",
    ):
        op.execute(f"REVOKE ALL ON FUNCTION {assinatura} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {assinatura} TO financas_app")


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS public.auth_revogar_refresh(uuid, timestamptz)"
    )
    op.execute("DROP FUNCTION IF EXISTS public.auth_refresh_revogado(uuid)")
    op.execute("DROP TABLE IF EXISTS public.refresh_tokens_revogados")
