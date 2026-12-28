"""Nome de conta único por tenant (CORE-01/B2).

Homônimos existentes são renomeados, nunca apagados: o mais antigo de cada
grupo (created_at, depois id) mantém o nome e os demais ganham o sufixo
' (<8 primeiros caracteres do id>)'. Depois, o índice impede novos homônimos
no mesmo tenant, sem diferenciar caixa nem espaços nas pontas.
"""

from alembic import op

revision = "b2c4e6a8d0f1"
down_revision = "2a810b4de073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE public.contas
        SET nome = left(btrim(contas.nome), 109) || ' (' || left(contas.id::text, 8) || ')'
        FROM (
            SELECT id,
                   row_number() OVER (
                       PARTITION BY tenant_id, lower(btrim(nome))
                       ORDER BY created_at, id
                   ) AS ordem
            FROM public.contas
        ) r
        WHERE r.id = contas.id AND r.ordem > 1
    """)
    op.execute(
        "CREATE UNIQUE INDEX uq_contas_tenant_nome "
        "ON public.contas (tenant_id, lower(btrim(nome)))"
    )


def downgrade() -> None:
    # Os nomes renomeados no upgrade não são desfeitos.
    op.execute("DROP INDEX IF EXISTS public.uq_contas_tenant_nome")
