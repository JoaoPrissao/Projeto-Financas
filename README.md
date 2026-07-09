# Projeto Finanças

SaaS de controle de despesas e finanças pessoais. Sistema multi-tenant com foco em estabilidade, registro rápido de contas e integração inteligente via WhatsApp + IA.

## Stack

| Camada | Tecnologia |
|---|---|
| Backend | Python 3.12 + FastAPI + SQLAlchemy 2.0 (async) |
| Banco de dados | PostgreSQL 16 (shared schema + RLS) |
| Migrations | Alembic |
| Frontend | Next.js 15 + TypeScript + Tailwind + shadcn/ui *(Fase 5)* |
| Integração | Meta Cloud API (WhatsApp) + Claude API (IA) *(Fase 4)* |
| Infra dev | Docker Compose |

## Como rodar

### Pré-requisitos
- Docker Desktop instalado e rodando
- Git

### Setup

```bash
# Clone o repositório
git clone <url-do-repo>
cd projeto-financas

# Copie as variáveis de ambiente
cp .env.example .env

# Suba os containers
docker compose up -d

# Verifique
docker compose ps
curl http://localhost:8000/health
```

### Endpoints úteis (dev)
- **API:** http://localhost:8000
- **Swagger UI:** http://localhost:8000/docs
- **Health check:** http://localhost:8000/health

### Comandos úteis

```bash
# Ver logs do backend
docker compose logs -f backend

# Acessar o banco via psql
docker compose exec db psql -U financas -d financas_db

# Parar tudo
docker compose down

# Parar e apagar dados do banco
docker compose down -v
```

## Convenções

- **Idioma do código:** Português (variáveis, endpoints, mensagens)
- **Commits:** Prefixos em inglês (`feat:`, `fix:`, `ci:`, etc.)


## Documentação

Documentação completa no Obsidian: `Projects/Projeto Financas/`
