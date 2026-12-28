"""Cores das categorias globais do seed (UI-01/FU-cores).

Sem `cor`, o gráfico de gastos por categoria dos relatórios sai todo cinza em
modo API. Esta migração de dados preenche as 13 categorias globais
(`tenant_id IS NULL`) pela chave (nome, tipo): "Outros" existe em despesa e em
receita. Só preenche onde `cor` é NULL, então nenhuma cor já definida é
sobrescrita. A paleta é de aparência e pode ser trocada por outra migração.
"""

from alembic import op

revision = "d4e6f8a0c2b3"
down_revision = "c3d5f7a9b1e2"
branch_labels = None
depends_on = None

CORES = [
    ("Alimentação", "despesa", "#E4A93F"),
    ("Transporte", "despesa", "#5B9BD5"),
    ("Moradia", "despesa", "#A78BDA"),
    ("Saúde", "despesa", "#DE7160"),
    ("Lazer", "despesa", "#4FB8B0"),
    ("Educação", "despesa", "#D98BB5"),
    ("Compras", "despesa", "#C9B458"),
    ("Contas e Assinaturas", "despesa", "#7C8CF0"),
    ("Outros", "despesa", "#8D8F94"),
    ("Salário", "receita", "#63B584"),
    ("Freelance", "receita", "#8CCB6B"),
    ("Investimentos", "receita", "#4C9F70"),
    ("Outros", "receita", "#8D8F94"),
]


def upgrade() -> None:
    valores = ", ".join(f"('{nome}', '{tipo}', '{cor}')" for nome, tipo, cor in CORES)
    op.execute(f"""
        UPDATE public.categorias AS c
        SET cor = v.cor
        FROM (VALUES {valores}) AS v(nome, tipo, cor)
        WHERE c.tenant_id IS NULL
          AND c.cor IS NULL
          AND c.nome = v.nome
          AND c.tipo = v.tipo
    """)


def downgrade() -> None:
    # As globais não são editáveis pelo tenant (RLS), então não há cor própria a preservar.
    op.execute("UPDATE public.categorias SET cor = NULL WHERE tenant_id IS NULL")
