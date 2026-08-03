# Projeto Financas

## Instrucoes para o assistente (IMPORTANTE)

### Ao iniciar qualquer conversa

1. O indice das notas de `Projects/Projeto Financas/` ja e injetado no contexto no inicio da sessao — nao refazer a checagem na mao. Se o aviso disser que o Obsidian esta fechado, perguntar ao usuario se ele quer abrir antes de continuar.

2. A chave da Local REST API fica em `~/.claude/obsidian-rest-key`, fora deste repo. Sempre ler do arquivo, nunca escrever o valor em lugar nenhum:
   ```bash
   curl -s -k -H "Authorization: Bearer $(cat ~/.claude/obsidian-rest-key)" \
     "https://127.0.0.1:27124/vault/Projects/Projeto%20Financas/<Nota>.md"
   ```

3. **Ler primeiro `Projects/Projeto Financas/Estado Atual.md`** — e o snapshot canonico, em ordem cronologica. As entradas mais recentes ficam no fim do arquivo.

### Notas de referencia no Obsidian

| Nota | Para que serve |
|---|---|
| `Estado Atual.md` | Snapshot canonico, log cronologico de cada fatia entregue |
| `Arquitetura.md` | Estrutura tecnica detalhada |
| `Banco de Dados.md` | Schema, RLS, migrations |
| `API Endpoints.md` | Rotas e contratos |
| `Telas e Fluxos.md` | Rotas do frontend e estado de cada tela |
| `Regras de Negocio.md` | Logica de dominio |
| `Integração WhatsApp.md` | Decisoes travadas da feature de WhatsApp + LLM |
| `Roadmap.md` / `Backlog Priorizado.md` | O que vem depois |
| `Plano - Tags de Transacao.md` | Plano da feature de tags: schema `tags`/`transacao_tags`, CRUD, resolucao get-or-create |
| `Ativacao API - Checklist.md` | Runbook de ligar o modo `api` |

### Preferencias do usuario
- Comunicacao em **portugues brasileiro**
- Nao gastar tokens explorando o codebase para coisas ja documentadas — usar Obsidian e este arquivo primeiro
- Respostas curtas e diretas

### Trabalho em multiplas maquinas (IMPORTANTE)
Este projeto e desenvolvido em **mais de uma maquina** com Claude Code. Para os ambientes "pensarem igual", o contexto canonico vive em **dois lugares sincronizados**, nunca so na memoria local:
1. **GitHub** — codigo + este `CLAUDE.md` (fonte da verdade tecnica). Sempre commitar/pushar na branch antes de trocar de maquina.
2. **Obsidian** (`Projects/Projeto Financas/`, sincronizado via OneDrive) — decisoes, regras de negocio, log de progresso. Ler no inicio de toda conversa.

A **memoria automatica do Claude Code** (`~/.claude/...`) e **local de cada maquina** — NAO confiar nela para continuidade entre maquinas.

---

## O que e este projeto
SaaS multi-tenant de controle de despesas e financas pessoais. Foco em registro rapido de lancamentos e integracao com WhatsApp: o usuario manda "gastei 50 no mercado" e o app extrai e registra a transacao apos confirmacao.

## Stack

| Camada | Tecnologia |
|---|---|
| Backend | Python 3.12 + FastAPI + SQLAlchemy 2.0 (async) |
| Banco | PostgreSQL 16 — shared schema + RLS por tenant |
| Migrations | Alembic |
| Frontend | Next.js 15 (App Router) + TypeScript + Tailwind + shadcn/ui |
| Testes | pytest (backend), Vitest (frontend) |
| Integracao | Meta Cloud API (WhatsApp) + API de LLM para extracao |
| Infra dev | Docker Compose |

## Estrutura de diretorios
```
backend/
  app/
    main.py
    core/       config.py, database.py, deps.py, security.py
    api/v1/     auth, categorias, contas, dashboard, orcamentos,
                relatorios, tags, transacoes, whatsapp, whatsapp_webhook
    models/     tenant, usuario, conta, categoria, transacao, tag,
                transacao_tag, orcamento, fatura, parcelamento, recorrencia,
                canal_whatsapp, codigo_pareamento, conversa_bot,
                mensagem_whatsapp_processada
    schemas/    contratos Pydantic
    services/   auth_service, whatsapp_service, whatsapp_dominio,
                whatsapp_extrator, whatsapp_emissor, whatsapp_payload
  alembic/versions/
  tests/

frontend/src/
  app/          App Router (dashboard, transacoes, orcamentos,
                relatorios, configuracoes, api/auth/*)
  middleware.ts route-guard + renovacao proativa de JWT
  lib/
    fontes-dados/  adapters `mock` e `api` atras de um contrato unico
    auth/jwt.ts    verificacao HS256 via jose
  components/
```

## Migrations (Alembic)
| Revisao | O que faz |
|---|---|
| `154ab636ee66` | Schema inicial (Fase 2) |
| `3389a6607668` | CHECK de tipo/sentido |
| `7f3a9c2b1d84` | Funcoes de auth pre-tenant (SECURITY DEFINER) |
| `ab9252316b34` | Tags de transacao |
| `d4e1c2b3a5f6` | Canais de WhatsApp, codigos de pareamento, conversas do bot |
| `f7a3c9e1b2d5` | Dedupe de mensagens do webhook |

**Atencao:** mergear PR nao aplica migration. Rodar `alembic upgrade head` no container antes de testar contra o banco de dev.

## Arquitetura de dados e seguranca
- **Multi-tenant shared schema com RLS.** Toda query roda sob `SET LOCAL app.current_tenant`.
- **Problema chicken-egg de pre-autenticacao** (login e pareamento de WhatsApp nao tem tenant ainda): resolvido com funcoes **SECURITY DEFINER blindadas** (`auth_buscar_usuario_por_email`, `whatsapp_resolver_canal`, `whatsapp_consumir_codigo`). Elas resolvem o tenant e o resto roda sob RLS normal.
- Auth no frontend: cookie `httpOnly` (`financas.sessao`) + `middleware.ts` verificando assinatura/exp via `jose`, com refresh proativo (buffer de 60s). **Nao usar `localStorage` para token.**

## Fonte de dados do frontend
- Env unica: `NEXT_PUBLIC_FONTE_DADOS` (`mock` | `api`). Default de desenvolvimento e `mock`.
- `resolverModoFonteDados` cai para `mock` em qualquer valor desconhecido — isso e intencional (lado seguro), nao um fail-open.
- O middleware e mode-aware: em `mock` so checa presenca do cookie; em `api` valida JWT e renova.
- `AUTH_SECRET_KEY` do frontend precisa ser igual ao `SECRET_KEY` do backend.

## Convencoes
- Idioma do codigo: **portugues** (nomes de variaveis, endpoints, mensagens)
- Mensagens de commit: **Conventional Commits em ingles** (`feat:`, `fix:`, `docs:`, `test:`, `chore:`)
- Design e plano de cada fatia vao em `docs/design/<data>-<assunto>-design.md` e `-plano.md`
- TDD: teste antes da implementacao
- Fatiar entregas verticalmente (backend e frontend em fatias separadas, com PR por fatia)

## Regras de negocio importantes
- **WhatsApp — confirmar SEMPRE antes de gravar.** O sim/nao e determinístico no servico (match de palavras), nao gasta chamada de LLM.
- Escopo MVP do bot: so despesa e receita.
- Conta do lancamento pelo WhatsApp = conta padrao do canal; o LLM **nunca** escolhe a conta.
- Categoria pode vir nula — o frontend precisa renderizar "Sem categoria".
- `tipo` de transacao pode ser `transferencia`, e nesse caso **nao** leva sinal negativo na lista.
- Transferencia gera **2 pernas**; ambas carregam `tags`.
- `tags` e lista de strings ordenada alfabeticamente, presente em `POST`/`PUT`/`GET /transacoes`.
- `categoria_id` e `conta_id` devem ser preservados na edicao.
- `telefone` em `canais_whatsapp` e UNIQUE **global** (nao por tenant).
- Pendencia de conversa do bot expira em ~15 min; codigo de pareamento em 10 min, single-use.
- O extrator de LLM e **lazy**: o onboarding funciona sem chave de LLM configurada.
