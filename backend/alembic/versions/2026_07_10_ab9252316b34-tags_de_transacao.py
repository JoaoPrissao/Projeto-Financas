"""tags de transacao

Revision ID: ab9252316b34
Revises: 7f3a9c2b1d84
Create Date: 2026-07-10 16:56:27.458175-03:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'ab9252316b34'
down_revision: Union[str, None] = '7f3a9c2b1d84'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'tags',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('nome', sa.String(length=40), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'nome', name='uq_tags_tenant_nome'),
    )
    op.create_index(op.f('ix_tags_tenant_id'), 'tags', ['tenant_id'])

    op.create_table(
        'transacao_tags',
        sa.Column('transacao_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tag_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tenant_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(['transacao_id'], ['transacoes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tag_id'], ['tags.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('transacao_id', 'tag_id'),
    )
    op.create_index(op.f('ix_transacao_tags_tenant_id'), 'transacao_tags', ['tenant_id'])

    # GRANT explícito — o GRANT ... ON ALL TABLES da migration inicial
    # (154ab636ee66) só cobriu as tabelas que existiam naquele momento.
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON tags TO financas_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON transacao_tags TO financas_app;")

    # RLS — mesmo padrão tenant_isolation de contas/orcamentos/transacoes.
    tenant_expr = "NULLIF(current_setting('app.current_tenant', true), '')::uuid"
    for tabela in ("tags", "transacao_tags"):
        op.execute(f"ALTER TABLE {tabela} ENABLE ROW LEVEL SECURITY;")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {tabela} "
            f"USING (tenant_id = {tenant_expr}) "
            f"WITH CHECK (tenant_id = {tenant_expr});"
        )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON transacao_tags;")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON tags;")
    op.execute("REVOKE ALL ON transacao_tags FROM financas_app;")
    op.execute("REVOKE ALL ON tags FROM financas_app;")
    op.drop_index(op.f('ix_transacao_tags_tenant_id'), table_name='transacao_tags')
    op.drop_table('transacao_tags')
    op.drop_index(op.f('ix_tags_tenant_id'), table_name='tags')
    op.drop_table('tags')
