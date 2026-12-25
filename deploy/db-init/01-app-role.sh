#!/bin/sh
# Cria o role da aplicação no init do banco (só roda com volume novo).
# Sem privilégios de tabela (os grants vêm das migrações) e sem BYPASSRLS.
# A senha vem de APP_DB_PASSWORD; sem ela o init falha em vez de criar um role fraco.
set -eu

: "${APP_DB_PASSWORD:?APP_DB_PASSWORD não definida}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v senha="$APP_DB_PASSWORD" <<'SQL'
CREATE ROLE financas_app LOGIN PASSWORD :'senha';
SQL
