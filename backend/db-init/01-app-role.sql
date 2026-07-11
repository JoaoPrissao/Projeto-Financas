-- Cria o role da aplicação no init do banco (volume novo).
-- Role SEM privilégios de tabela (grants vêm na migration) e SEM BYPASSRLS.
-- A senha aqui DEVE bater com APP_DB_PASSWORD / DATABASE_URL no .env.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'financas_app') THEN
        CREATE ROLE financas_app LOGIN PASSWORD 'financas_app_dev';
    END IF;
END
$$;
