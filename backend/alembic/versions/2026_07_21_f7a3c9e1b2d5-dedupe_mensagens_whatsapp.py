"""dedupe de mensagens do webhook whatsapp (tabela global + funcao claim)

Revision ID: f7a3c9e1b2d5
Revises: d4e1c2b3a5f6
Create Date: 2026-07-21 10:00:00.000000-03:00

Tabela global (sem RLS: nao tem tenant, guarda so ids opacos da Meta) e uma
funcao SECURITY DEFINER que faz o claim atomico de um message_id — o INSERT
... ON CONFLICT DO NOTHING serve de trava contra reentregas concorrentes.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f7a3c9e1b2d5"
down_revision: Union[str, None] = "d4e1c2b3a5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE mensagens_whatsapp_processadas (
            message_id text PRIMARY KEY,
            recebida_em timestamptz NOT NULL DEFAULT now()
        );
        """
    )
    op.execute(
        "GRANT SELECT, INSERT ON mensagens_whatsapp_processadas TO financas_app;"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION whatsapp_registrar_mensagem(p_message_id text)
        RETURNS boolean
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $fn$
        DECLARE
            v_inserido boolean;
        BEGIN
            INSERT INTO public.mensagens_whatsapp_processadas (message_id)
            VALUES (p_message_id)
            ON CONFLICT (message_id) DO NOTHING;
            v_inserido := FOUND;   -- FOUND = true se o INSERT afetou 1 linha
            RETURN v_inserido;
        END;
        $fn$;
        """
    )
    op.execute(
        "REVOKE ALL ON FUNCTION whatsapp_registrar_mensagem(text) FROM PUBLIC;"
    )
    op.execute(
        "GRANT EXECUTE ON FUNCTION whatsapp_registrar_mensagem(text) "
        "TO financas_app;"
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS whatsapp_registrar_mensagem(text);")
    op.execute("DROP TABLE IF EXISTS mensagens_whatsapp_processadas;")
