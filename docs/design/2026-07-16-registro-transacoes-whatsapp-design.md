# Registro de transações por WhatsApp — Fase 1 (cérebro + onboarding, canal simulado)

**Data:** 2026-07-16
**Status:** design aprovado, aguardando implementação
**Escopo desta fase:** Fatia 1 (C1) — o "cérebro" (extração por LLM + confirmação) e o
onboarding (pareamento telefone→tenant), exercitados por um **canal simulado** (endpoint
interno de desenvolvimento). **Sem** integração com a Meta Cloud API nesta fase.

---

## 1. Objetivo e contexto

A funcionalidade permite ao usuário registrar uma transação enviando uma mensagem em
linguagem natural — por exemplo *"gastei 50 no mercado"* — que o sistema interpreta,
confirma e grava como despesa/receita na conta do usuário.

Esta é a primeira fatia entregável. Ela constrói e valida toda a lógica de domínio
(interpretar a mensagem, pedir confirmação, gravar a transação) e o onboarding
(vincular um número de telefone a um tenant), **isolando** essa lógica do transporte
real do WhatsApp. O canal real (webhook da Meta Cloud API) entra numa fase seguinte e
apenas *alimenta* o mesmo cérebro — nenhuma regra de negócio muda quando ele chegar.

O motivo do recorte: a integração com a Meta tem custo de setup alto (conta de negócios,
número verificado, revisão de app, verificação de assinatura de webhook) e não agrega
valor de produto até o cérebro existir e estar testado. Simulando o canal, todo o valor
é construído e demonstrável ponta a ponta sem essa dependência externa.

### O que entra (MVP)

- Registrar **despesa** ou **receita** a partir de uma mensagem de texto.
- **Sempre** confirmar antes de gravar (fluxo pendente → confirmado).
- Campos não informados na mensagem: **conta** = conta padrão do canal; **categoria** =
  inferida pelo LLM (ou nula, se não houver correspondência).
- Onboarding por **código de pareamento** gerado no app.

### O que fica de fora (fases seguintes)

- Webhook real da Meta Cloud API e verificação de assinatura (Fase 2).
- Consultas, relatórios, edição ou exclusão de transações via chat.
- Transferências via chat.
- Escolha de conta pelo LLM (na Fase 1 a conta é sempre a conta padrão do canal).
- Rate limiting / antiabuso do canal (o canal simulado é dev-only; o webhook real
  tratará isso na Fase 2).

---

## 2. Arquitetura

Quatro componentes, cada um com uma responsabilidade única e testável isoladamente:

1. **Extrator** — interface *provider-agnostic* que recebe o texto do usuário + um
   contexto (categorias do tenant, conta padrão, data de hoje) e devolve uma intenção
   estruturada (`IntencaoExtraida`) ou "não entendi". Uma implementação usa a API de LLM
   (OpenAI GPT-mini) com *structured outputs*; uma implementação falsa/determinística
   (`ExtratorFake`) serve aos testes.

2. **Serviço de conversa** — a máquina de estado. Recebe `(telefone, texto)` já com o
   tenant resolvido, decide o que fazer com base no estado da conversa (sem pendência /
   aguardando confirmação), chama o Extrator quando preciso, monta o texto de resposta e,
   na confirmação, grava a transação. É onde vive toda a regra de negócio.

3. **Onboarding / pareamento** — gera o código no app (autenticado) e o consome pelo
   canal (pré-tenant), vinculando `telefone → tenant` e definindo a conta padrão do canal.

4. **Canal simulado** — endpoint HTTP interno (dev-only) que faz o papel do WhatsApp:
   recebe `(telefone, texto)` e devolve o texto que o bot "responderia". É o ponto de
   entrada de testes e demonstração.

### Resolução telefone→tenant e o problema do RLS

O banco roda sob RLS *fail-closed*: sem o GUC `app.current_tenant` setado, o role
`financas_app` não enxerga nenhuma linha de negócio (ver `backend/app/core/deps.py`).
Uma mensagem que chega pelo canal **não tem JWT** e, portanto, **não tem tenant** ainda —
é o mesmo problema *chicken-and-egg* que o login já resolve.

A solução reaproveita o padrão de autenticação: funções **`SECURITY DEFINER`** blindadas
(mesmo molde de `auth_buscar_usuario_por_email`) fazem a resolução pré-tenant, cirúrgica
e mínima. Depois disso o fluxo aplica `SET LOCAL app.current_tenant` (via
`aplicar_tenant`) e **todo o resto roda sob RLS normal** — carregar categorias/contas,
ler/gravar o estado da conversa, inserir a transação.

Fluxo de uma mensagem:

```
(telefone, texto)
   │
   ▼
[SECURITY DEFINER] whatsapp_resolver_canal(telefone) ──► tenant_id? conta_padrao_id? ativo?
   │                                     │
   │ não vinculado / inativo             │ vinculado e ativo
   ▼                                     ▼
tratar como onboarding            aplicar_tenant(tenant_id)  (SET LOCAL)
(consumir código, se for)                │
                                         ▼
                                  === sob RLS do tenant ===
                                  carregar conversa + contexto (categorias, conta padrão)
                                  máquina de estado → (Extrator | confirmar | gravar)
                                         │
                                         ▼
                                  resposta em texto do bot
```

---

## 3. Modelo de dados

Três tabelas novas (uma migration cada, ou uma migration agrupando as três + as funções).
Todas seguem as convenções do repo: `UUIDMixin` (`gen_random_uuid()`), `TimestampMixin`
(`created_at`/`updated_at` em `TIMESTAMPTZ`), nomes em snake_case pt-br, `Numeric(14,2)`
para valores.

### 3.1 `canais_whatsapp` — o vínculo telefone↔tenant

| coluna            | tipo                         | notas                                            |
|-------------------|------------------------------|--------------------------------------------------|
| `id`              | uuid PK                      | mixin                                             |
| `tenant_id`       | uuid FK `tenants` CASCADE    | not null, index                                   |
| `telefone`        | varchar                      | not null, **UNIQUE global** (um telefone → um tenant) |
| `conta_padrao_id` | uuid FK `contas`             | not null — conta onde as transações são gravadas  |
| `ativo`           | boolean                      | not null, default true                            |
| timestamps        | —                            | mixin                                             |

- **RLS:** política padrão `tenant_isolation` (mesmo `USING/WITH CHECK` de `transacoes`),
  para leitura/escrita **autenticada** (tela de configurações do app).
- A **resolução inbound** (canal, pré-tenant) NÃO usa RLS — usa a função
  `whatsapp_resolver_canal` (§3.4).
- `telefone` é UNIQUE **global** (fora do escopo de tenant), porque a resolução inbound
  precisa achar o tenant a partir só do telefone. Guardar dígitos normalizados.

### 3.2 `codigos_pareamento` — o onboarding

| coluna            | tipo                       | notas                                              |
|-------------------|----------------------------|----------------------------------------------------|
| `id`              | uuid PK                    | mixin                                              |
| `tenant_id`       | uuid FK `tenants` CASCADE  | not null, index                                    |
| `usuario_id`      | uuid FK `usuarios` CASCADE | not null — quem gerou                              |
| `conta_padrao_id` | uuid FK `contas`           | not null — conta escolhida no app ao gerar         |
| `codigo`          | varchar(6)                 | not null — 6 dígitos                               |
| `expira_em`       | timestamptz                | not null — `now() + 10min`                         |
| `usado_em`        | timestamptz null           | null enquanto não consumido                        |
| timestamps        | —                          | mixin                                              |

- **RLS:** `tenant_isolation` — a **geração** do código roda autenticada (usuário logado
  no app), sob o tenant do JWT.
- O **consumo** (canal, pré-tenant) usa a função `whatsapp_consumir_codigo` (§3.4).
- Índice em `(codigo)` para o lookup do consumo.

### 3.3 `conversas_bot` — o estado da máquina

| coluna       | tipo                       | notas                                                     |
|--------------|----------------------------|-----------------------------------------------------------|
| `id`         | uuid PK                    | mixin                                                     |
| `tenant_id`  | uuid FK `tenants` CASCADE  | not null, index                                           |
| `telefone`   | varchar                    | not null, **UNIQUE** (uma conversa pendente por telefone) |
| `estado`     | varchar                    | not null — `sem_pendencia` \| `aguardando_confirmacao`    |
| `intencao`   | jsonb null                 | a `IntencaoExtraida` pendente (só em `aguardando_...`)    |
| `expira_em`  | timestamptz null           | validade da pendência (`now() + 15min`)                  |
| timestamps   | —                          | mixin                                                    |

- **RLS:** `tenant_isolation`. Toda leitura/escrita aqui acontece **depois** de
  `aplicar_tenant`, portanto sob RLS normal — sem SECURITY DEFINER.
- CHECK: `estado IN ('sem_pendencia', 'aguardando_confirmacao')`.
- Um registro por telefone (upsert por `telefone`). Uma pendência expirada é tratada como
  `sem_pendencia` na leitura.

### 3.4 Funções `SECURITY DEFINER` (pré-tenant)

Mesmo molde blindado das funções de auth: `LANGUAGE sql`/`plpgsql`, `SECURITY DEFINER`,
`SET search_path = pg_catalog, public`, `REVOKE ALL FROM PUBLIC`,
`GRANT EXECUTE TO financas_app`, corpo mínimo, **sem SQL dinâmico**.

**`whatsapp_resolver_canal(p_telefone text)`** → `(tenant_id uuid, conta_padrao_id uuid, ativo boolean)`
Retorna o vínculo do telefone (0 ou 1 linha). Usada no início de toda mensagem inbound.

**`whatsapp_consumir_codigo(p_codigo text, p_telefone text)`** → `(tenant_id uuid)`
Atômica: valida o código (existe, não expirado, `usado_em IS NULL`), marca `usado_em = now()`,
e faz o *upsert* em `canais_whatsapp` (cria/reativa o vínculo `telefone → tenant` com a
`conta_padrao_id` do código). Retorna o `tenant_id` vinculado, ou vazio se o código for
inválido/expirado/já usado. É o único ponto que escreve o vínculo pré-tenant.

---

## 4. Contrato do Extrator

Interface estável, com uma implementação de produção (OpenAI) e uma de teste (fake).

```
extrair(texto: str, contexto: ContextoExtracao) -> ResultadoExtracao
```

**`ContextoExtracao`** (o que o serviço injeta):
- `categorias`: lista de `{nome, tipo}` do tenant (próprias + globais) — para o LLM
  inferir a categoria por nome.
- `conta_padrao`: nome da conta padrão (informativo, para dar contexto ao modelo).
- `hoje`: data corrente (`America/Sao_Paulo`) — para resolver "ontem", "hoje", etc.

**`ResultadoExtracao`** — união simples:
- **entendeu:** `IntencaoExtraida`
- **não entendeu:** sinalizador `nao_entendi` (o texto não descreve uma transação).

**`IntencaoExtraida`:**
| campo       | tipo                    | regra                                             |
|-------------|-------------------------|---------------------------------------------------|
| `tipo`      | `despesa` \| `receita`  | obrigatório                                       |
| `valor`     | decimal                 | obrigatório, **> 0**                              |
| `descricao` | string                  | obrigatório, curta (≤ 200 chars)                  |
| `categoria` | string \| null          | nome; o serviço mapeia para `categoria_id` (§5)   |
| `data`      | `YYYY-MM-DD`            | default = hoje se não informado                   |

Note que `IntencaoExtraida` **não** carrega conta na Fase 1 — a conta é sempre a conta
padrão do canal (ver §7, decisões). O `sentido` também não vem do LLM: o serviço o deriva
de `tipo` (`despesa→saida`, `receita→entrada`), respeitando o CHECK `ck_transacoes_tipo_sentido`.

**Implementação OpenAI (`ExtratorOpenAI`):**
- Chamada à API de LLM com *structured outputs* (JSON schema `strict`), `temperature=0`
  (saída determinística).
- Modelo e chave via configuração: `OPENAI_API_KEY`, `OPENAI_MODEL` (default no GPT-mini).
  Nunca versionados — variáveis de ambiente/Settings.
- Falha de rede/timeout/JSON inválido → o serviço trata como `nao_entendi` e responde
  pedindo para o usuário tentar de novo (nunca derruba a request).

**Implementação fake (`ExtratorFake`):** determinística, sem rede, injetável nos testes
via *dependency override* do FastAPI. Reconhece um conjunto fixo de frases para exercitar
a máquina de estado.

---

## 5. Máquina de estado (serviço de conversa)

Entrada: `(tenant_id, telefone, texto)` — tenant já resolvido e aplicado (SET LOCAL).
Saída: texto da resposta do bot. Carrega a conversa por `telefone` (ausente ou expirada =
`sem_pendencia`).

**Estado `sem_pendencia`:**
1. `Extrator.extrair(texto, contexto)`.
2. `nao_entendi` → responde ajuda com exemplo (*"não entendi — tente algo como 'gastei 50
   no mercado'"*). Sem mudança de estado.
3. `IntencaoExtraida` → preenche defaults (conta padrão; categoria mapeada; data),
   grava a intenção, seta `estado = aguardando_confirmacao`, `expira_em = now()+15min`, e
   responde o resumo + *"confirma? (sim/não)"*.

**Estado `aguardando_confirmacao`** (pendência não expirada) — classifica a resposta com
**correspondência de palavras determinística no serviço** (não gasta LLM no sim/não):
1. **Afirmação** (`sim`, `ok`, `confirma`, `isso`, `pode`, `👍`, …) → grava a transação a
   partir da intenção, limpa a pendência (`estado = sem_pendencia`, `intencao = null`),
   responde *"registrado ✓"* + resumo.
2. **Negação** (`não`, `nao`, `cancela`, `errado`, …) → descarta, limpa a pendência,
   responde *"ok, descartei"*.
3. **Outra coisa** → re-extrai o texto como nova intenção:
   - extraiu → **substitui** a pendência e pede confirmação de novo;
   - `nao_entendi` → **reforça**: repete o resumo pendente e pede *sim/não*.

Pendência expirada → tratada como `sem_pendencia` (re-extrai a mensagem atual).

**Gravação da transação** (na afirmação): INSERT em `transacoes` sob RLS, com
`tenant_id` corrente, `conta_id = conta_padrao_id` do canal, `tipo`/`sentido` derivados,
`valor`, `data`, `descricao`, e `categoria_id` resolvido do nome:

> **Mapeamento de categoria:** o serviço procura, entre as categorias do tenant (próprias +
> globais) do mesmo `tipo`, uma cujo nome bata com o retornado pelo LLM
> (case-insensitive, sem acento). Sem correspondência ou `categoria = null` →
> `categoria_id = NULL` (a coluna é nullable). Nunca inventa categoria.

---

## 6. Endpoints

**`POST /whatsapp/parear`** *(JWT, autenticado)*
Body `{ conta_padrao_id }` (validado sob RLS: precisa pertencer ao tenant). Gera um código
de 6 dígitos, grava em `codigos_pareamento` (`expira_em = now()+10min`). Resposta:
`{ codigo, expira_em }`.

**`GET /whatsapp/canal`** *(JWT)*
Status do vínculo do tenant: `{ conectado: bool, telefone?, conta_padrao_id?, ativo? }`.
Alimenta a tela de configurações (Fatia 1b).

**`DELETE /whatsapp/canal`** *(JWT)*
Despareia: remove o vínculo do tenant (o telefone volta a ficar livre para novo
pareamento). Idempotente — sem vínculo, responde sucesso mesmo assim.

**`POST /whatsapp/simulacao`** *(dev-only — ver §7 segurança)*
Body `{ telefone, texto }`. Faz o papel do WhatsApp: resolve o canal, roda o
onboarding/máquina de estado, e devolve `{ resposta }` — o texto que o bot responderia.
Este é o endpoint de teste/demonstração; o webhook real da Meta o substitui na Fase 2
chamando o **mesmo** serviço de conversa.

**Fluxo de onboarding pelo canal:** se `whatsapp_resolver_canal(telefone)` não achar
vínculo, o `texto` é interpretado como possível código: normaliza, e se casar com 6
dígitos chama `whatsapp_consumir_codigo`. Sucesso → responde *"conectado ✓"*; senão →
instrui a gerar o código no app (Configurações). Telefone já vinculado → fluxo normal de
mensagem.

---

## 7. Segurança e decisões

**Superfície do canal simulado:** `POST /whatsapp/simulacao` **não** tem JWT e por isso é
estritamente dev-only. Duas barreiras:
- só é registrado quando `AMBIENTE == "dev"` (em produção o endpoint **não existe** → 404,
  não é superfície de ataque);
- exige um header com segredo compartilhado (`WHATSAPP_SIMULACAO_SECRET`) mesmo em dev,
  para não ser acionável por engano.

**Funções `SECURITY DEFINER`:** escopo mínimo, `search_path` fixo, `REVOKE ALL FROM PUBLIC`
+ `GRANT EXECUTE TO financas_app`, sem SQL dinâmico — idêntico à blindagem já usada nas
funções de auth. Só resolvem/consomem o vínculo; nada além.

**Segredos:** `OPENAI_API_KEY`, `WHATSAPP_SIMULACAO_SECRET` via ambiente/Settings, nunca
versionados.

**Telefone:** tratado como identificador opaco; normalizado (só dígitos) antes de gravar
e resolver.

**Decisões / simplificações deliberadas da Fase 1** (YAGNI — reduzem modos de falha sem
fechar portas futuras):
- **Conta não é escolhida pelo LLM.** Toda transação vai para a conta padrão do canal. A
  Fase 2 pode ensinar o LLM a reconhecer conta mencionada ("paguei no cartão X"); o
  contrato do Extrator fica estável, só ganha um campo opcional depois.
- **Sim/não é determinístico no serviço**, não uma chamada de LLM — mais barato e previsível.
- **Sem rate limiting** no canal (dev-only). Entra junto com o webhook real na Fase 2.

---

## 8. Verificação

- **Unitário:** máquina de estado + mapeamento de categoria/sentido/data, com
  `ExtratorFake` (determinístico, sem rede). Cobre: extrair→confirmar→gravar; negar;
  "outra coisa" (re-extrai / reforça); pendência expirada; `nao_entendi`.
- **Integração (Docker, ponta a ponta, offline):** sobe o compose, injeta `ExtratorFake`
  via *dependency override*, e roda o roteiro: `POST /whatsapp/parear` (autenticado) → obtém
  código → `POST /whatsapp/simulacao` com o código → vincula → `POST /whatsapp/simulacao`
  "gastei 50 no mercado" → `aguardando_confirmacao` → "sim" → transação gravada (verifica
  via `GET /transacoes` ou consulta direta). Determinístico, sem depender da OpenAI.
- **Smoke opcional (manual, fora do CI):** `ExtratorOpenAI` real contra a API, atrás de um
  marcador/variável, para validar o adapter e o prompt de verdade.

Critério de pronto da fatia: revisão aprovada, `pytest` verde, e o roteiro e2e passando
pelo canal simulado.

---

## 9. Fatiamento

**Fatia 1a — backend**
- Migration(s): `canais_whatsapp`, `codigos_pareamento`, `conversas_bot` (+ RLS/policies/
  grants) e as funções `whatsapp_resolver_canal` / `whatsapp_consumir_codigo`.
- Models SQLAlchemy das três tabelas.
- Interface `Extrator` + `ExtratorOpenAI` (structured outputs) + `ExtratorFake`.
- Serviço de conversa (máquina de estado) + mapeamento de categoria/sentido.
- Endpoints `POST /whatsapp/parear`, `GET`/`DELETE /whatsapp/canal`, `POST /whatsapp/simulacao`.
- Settings (`OPENAI_API_KEY`, `OPENAI_MODEL`, `WHATSAPP_SIMULACAO_SECRET`, guarda por `AMBIENTE`).
- Testes unitários + integração.

**Fatia 1b — frontend**
- Tela em **Configurações**: "Conectar WhatsApp" — escolher a conta padrão, gerar o código
  de pareamento, exibir código + validade + instrução de uso; mostrar estado
  conectado/desconectado; desparear.
- Consome `GET /whatsapp/canal`, `POST /whatsapp/parear`, `DELETE /whatsapp/canal`.

**Fase 2 (futuro, fora deste design)**
- Webhook real da Meta Cloud API (verificação de assinatura), alimentando o **mesmo**
  serviço de conversa; rate limiting; conta mencionada reconhecida pelo LLM; consultas via chat.
