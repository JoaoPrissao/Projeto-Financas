"""adiciona check tipo-sentido em transacoes

Revision ID: 3389a6607668
Revises: 154ab636ee66
Create Date: 2026-07-09 22:16:19.655225-03:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3389a6607668'
down_revision: Union[str, None] = '154ab636ee66'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_transacoes_tipo_sentido",
        "transacoes",
        "(tipo = 'despesa' AND sentido = 'saida') "
        "OR (tipo = 'receita' AND sentido = 'entrada') "
        "OR (tipo = 'transferencia')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_transacoes_tipo_sentido", "transacoes", type_="check"
    )
