# Webhook WhatsApp (Meta Cloud API) — Fase 2, Fatia 2a

**Data:** 2026-07-21
**Status:** design aprovado, aguardando plano de implementação
**Escopo desta fatia:** Fatia 2a — o canal **real** de entrada e saída de mensagens
(webhook da Meta Cloud API) ligado ao cérebro de conversa já existente. Inbound com
verificação de assinatura, deduplicação e processamento assíncrono; outbound via Graph
API. **Não** inclui rate limiting, mídia rica, reconhecimento de conta/categoria por
menção nem o setup operacional da Meta (fatias 2b/2c e trilha operacional).

---

## 1. Objetivo e contexto

A Fatia 1 construiu e validou o **cérebro** da conversa — `processar_mensagem(db,
extrator, telefone, texto) -> str` — exercitado por um canal simulado interno
(`POST /whatsapp/simulacao`). Esta fatia troca o transporte simulado pelo **transporte
real**: o webhook da Meta Cloud API entrega as mensagens e a resposta volta ao usuário
por uma chamada à Graph API. **Nenhuma regra de negócio muda** — o webhook apenas
alimenta o mesmo `processar_mensagem`.

A diferença estrutural que molda o design: o `/simulacao` é **síncrono**
(pergunta/resposta no mesmo HTTP), enquanto a Meta é **assíncrona**. A Meta faz `POST`
no webhook, espera um `200` rápido e **reentrega** a mensagem se não o receber; a resposta
ao usuário sai por uma chamada **separada** à Graph API. Como a extração por LLM leva
alguns segundos, o processamento não pode bloquear o `ack`.

### Alvo desta rodada

Código **pronto e testado localmente**: suíte automatizada verde e um smoke local com
payload real da Meta simulado por `curl` (assinatura calculada à mão). **Sem** depender de
criar conta de negócios, número verificado ou app na Meta — ligar de verdade fica para a
trilha operacional, quando as credenciais existirem.

### O que entra

- **GET `/webhook`** — verificação de subscrição da Meta (`hub.challenge`).
- **POST `/webhook`** — inbound: verificação de assinatura HMAC-SHA256, parse do payload,
  deduplicação por `message.id`, `ack 200` imediato e processamento em background.
- **Outbound** — envio da resposta do bot via Graph API, atrás de uma interface testável.
- **Desacoplamento do extrator** — o onboarding (pareamento) deixa de exigir
  `OPENAI_API_KEY` (resolve o follow-up `FU-1b-b`); vale para o `/simulacao` e o webhook.
- **Mensagens não-texto** — resposta orientando o usuário a mandar texto.

### O que fica de fora (fatias seguintes)

- Rate limiting e antiabuso por telefone; TTL/limpeza da tabela de deduplicação;
  retry/entrega *at-least-once* (Fatia 2b).
- Transcrição de áudio/imagem e outros tipos de mídia (fatia futura).
- Reconhecimento da **conta** e da **categoria** mencionadas explicitamente pelo LLM
  (Fatia 2c) — nesta fatia a conta continua sendo sempre a padrão do canal.
- Setup operacional da Meta (conta de negócios, número verificado, verify token de
  produção, revisão de app) e preenchimento de `NEXT_PUBLIC_WHATSAPP_NUMERO`.

---

## 2. Arquitetura e fluxo

Novo módulo de rota `app/api/v1/whatsapp_webhook.py`, montado sob
`/api/v1/whatsapp/webhook` (o `whatsapp.py` atual mantém `parear`/`canal`/`simulacao`).
O handler de inbound é deliberadamente **fino e rápido**; todo o trabalho pesado (LLM,
gravação, outbound) roda em `BackgroundTask`.

### Fluxo do POST inbound

1. **Raw body.** O handler recebe `Request` (não um model Pydantic), pois o corpo cru é
   necessário para o HMAC — parsear antes destruiria a fidelidade de bytes. Lê
   `raw = await request.body()`.
2. **Assinatura.** Calcula `hmac.new(APP_SECRET, raw, sha256).hexdigest()` e compara, com
   `hmac.compare_digest`, contra o header `X-Hub-Signature-256` (formato
   `sha256=<hex>`). Ausente ou divergente → `403`.
3. **Parse.** Função pura `extrair_eventos(payload) -> list[MensagemInbound]` percorre
   `entry[].changes[].value.messages[]`, produzindo um item por mensagem com
   `(telefone, message_id, tipo, texto|None)`. Eventos de `value.statuses` (entrega/leitura)
   e payloads sem `messages` produzem lista vazia.
4. **Dedupe + agendamento.** Usando a sessão curta e pré-tenant do request
   (`Depends(get_db)`, sem `SET LOCAL app.current_tenant` — a função de claim é SECURITY
   DEFINER e não precisa de tenant), faz o **claim atômico** do `message_id` (seção 5) e
   **commita** antes do ack, para que o registro seja durável entre reentregas. Se o claim
   teve sucesso (id novo), agenda o `BackgroundTask` de processamento (que abrirá **outra**
   sessão). Se colidiu (reentrega), ignora.
5. **Ack.** Responde `200` sempre — inclusive quando nada foi processável (statuses,
   malformado, duplicata). A Meta só precisa do `200`.

### BackgroundTask `processar_webhook(telefone, tipo, texto, message_id)`

Roda **após** a resposta HTTP, então **abre sua própria `AsyncSession`** (a sessão do
request, via `Depends(get_db)`, já foi fechada). Passos:

- Se `tipo != "text"` → envia a mensagem de orientação (seção 9) e encerra.
- Se `tipo == "text"` → chama `processar_mensagem(db, get_extrator, telefone, texto)` e
  envia a `resposta` retornada via `emissor.enviar(telefone, resposta)`. Commita.
- Erros (LLM indisponível, falha de rede no outbound) são logados; a semântica
  *at-most-once* (seção 5) aceita que, num erro, o usuário remande a mensagem. Retry
  automático é 2b.

O handler HTTP e o processador são **unidades separadas e testáveis em isolamento**: o
handler valida/deduplica/agenda; o processador orquestra cérebro + outbound.

---

## 3. Verificação de subscrição (GET `/webhook`)

A Meta valida o endpoint uma vez, ao configurar o webhook, com um `GET` de query:
`hub.mode=subscribe`, `hub.verify_token=<token>`, `hub.challenge=<número>`. Se
`hub.verify_token == WHATSAPP_VERIFY_TOKEN`, o handler devolve o `hub.challenge` **em
texto puro** com `200`; caso contrário, `403`. Esse endpoint não usa banco nem tenant.

---

## 4. Parse do payload (função pura)

`extrair_eventos(payload: dict) -> list[MensagemInbound]` é uma função pura (sem I/O),
o que a torna trivial de testar com fixtures de payload. Estrutura relevante do inbound
da Cloud API:

```json
{
  "object": "whatsapp_business_account",
  "entry": [{
    "changes": [{
      "field": "messages",
      "value": {
        "messaging_product": "whatsapp",
        "metadata": {"phone_number_id": "..."},
        "messages": [{
          "from": "5511998887789",
          "id": "wamid.HBgM...",
          "timestamp": "1690000000",
          "type": "text",
          "text": {"body": "gastei 50 no mercado"}
        }]
      }
    }]
  }]
}
```

- **Texto:** `type == "text"` → `MensagemInbound(telefone=from, message_id=id,
  tipo="text", texto=text.body)`.
- **Não-texto:** `type in {"audio","image","sticker","video","document","location",...}`
  → `MensagemInbound(..., tipo=type, texto=None)`.
- **Statuses:** `value.statuses` presente e `value.messages` ausente → ignorado (não
  entra na lista).
- **Malformado / ausente:** qualquer chave faltando é tolerada — o parser nunca levanta;
  no pior caso devolve lista vazia. O handler responde `200`.

O parser tolera múltiplas `entry`/`changes`/`messages` (a Meta pode lotear), embora o
comum seja uma por POST.

---

## 5. Deduplicação (claim atômico, at-most-once)

A Meta reentrega a mesma mensagem (mesmo `message.id`) em retries e em falhas de `ack`.
Sem defesa, uma reentrega reprocessaria a mensagem e poderia **duplicar uma transação**
já confirmada. A deduplicação é uma preocupação de **transporte** (não de negócio), então
vive **antes** de resolver o tenant e cobre igualmente onboarding e mensagem normal.

- **Tabela global** `mensagens_whatsapp_processadas(message_id text PRIMARY KEY,
  recebida_em timestamptz NOT NULL DEFAULT now())` — **sem RLS**: não tem `tenant_id` e
  guarda apenas identificadores opacos da Meta (nenhum dado de negócio, nenhum risco de
  vazamento cross-tenant).
- **Função SECURITY DEFINER** `whatsapp_registrar_mensagem(p_message_id text) RETURNS
  boolean`: faz `INSERT ... ON CONFLICT (message_id) DO NOTHING` e retorna `true` se
  inseriu (id novo, prossegue) ou `false` se colidiu (duplicata, ignora). Blindada no
  molde das funções pré-tenant existentes: `search_path` fixo, `REVOKE ALL ... FROM
  PUBLIC`, `GRANT EXECUTE ... TO financas_app`, sem SQL dinâmico.

O `INSERT ... ON CONFLICT` é o **claim**: entre duas reentregas concorrentes, só uma
insere e processa; a outra recebe `false` e para. Isso garante processamento único mesmo
sob corrida, sem lock explícito. **TTL/limpeza** da tabela fica para a 2b (na 2a ela só
cresce; volume trivial no alvo local).

---

## 6. Outbound — Emissor (molde do Extrator)

O envio da resposta é abstraído atrás de uma interface, espelhando o padrão
provider-agnostic já usado no extrator:

- **Protocolo** `EmissorWhatsapp` com `async def enviar(self, telefone: str, texto: str)
  -> None`.
- **`EmissorGraphApi`** (implementação real): `POST
  https://graph.facebook.com/{WHATSAPP_API_VERSION}/{WHATSAPP_PHONE_NUMBER_ID}/messages`,
  header `Authorization: Bearer {WHATSAPP_TOKEN}`, corpo:

  ```json
  {"messaging_product": "whatsapp", "to": "<telefone>", "type": "text",
   "text": {"body": "<resposta>"}}
  ```

  Usa `httpx.AsyncClient` com **import lazy** de `httpx` (mesmo padrão do `openai`), para
  não exigir a dependência em quem não envia. Erros de rede/HTTP são propagados como
  exceção e logados pelo processador.
- **`EmissorFake`** (testes): registra os envios em memória (`lista de (telefone, texto)`)
  para asserção, sem rede.
- **Factory** `get_emissor() -> EmissorWhatsapp`: devolve `EmissorGraphApi` quando a
  config está presente; se faltar `WHATSAPP_TOKEN`/`WHATSAPP_PHONE_NUMBER_ID` no uso real,
  falha de forma explícita e logada (o usuário não recebe resposta, mas o inbound não
  quebra). Nos testes injeta-se o fake.

---

## 7. Desacoplamento do extrator (`FU-1b-b`)

Hoje `/simulacao` declara `extrator: Extrator = Depends(get_extrator)`, o que **instancia
o extrator em toda requisição** — inclusive no onboarding (consumo do código de
pareamento), que não usa LLM. Sem `OPENAI_API_KEY`, isso derruba o onboarding com `503`.

**Mudança:** o extrator passa a ser criado **sob demanda**. `processar_mensagem` recebe
uma **factory** `get_extrator: Callable[[], Extrator]` em vez de uma instância; apenas
`_fluxo_mensagem` a invoca, e só quando vai de fato extrair. O ramo de onboarding
(`_onboarding`) nunca chama a factory, logo **nunca exige a key**.

- `/simulacao` deixa de usar `Depends(get_extrator)` e passa a factory `get_extrator`
  diretamente ao serviço.
- O webhook (background) passa a mesma factory.
- Nos testes, injeta-se `lambda: ExtratorFake(...)`.
- Se a factory falhar por falta de key durante um fluxo de mensagem real, o processador
  loga e (webhook) pode responder uma mensagem de indisponibilidade; no `/simulacao` o
  erro sobe como hoje. Comportamento no alvo local é normal (key presente).

Este é um **pré-requisito** da 2a: o webhook precisa que o onboarding funcione sem key,
já que a primeira mensagem de um número novo é sempre o código de pareamento.

---

## 8. Configuração (novas variáveis de ambiente)

Adicionadas a `app/core/config.py`, **todas opcionais no import** (padrão do
`OPENAI_API_KEY`): a ausência só importa quando o componente real é efetivamente usado.

| Variável | Uso |
|---|---|
| `WHATSAPP_APP_SECRET` | Verificação da assinatura HMAC do inbound. |
| `WHATSAPP_VERIFY_TOKEN` | Verificação de subscrição no `GET /webhook`. |
| `WHATSAPP_TOKEN` | Bearer da Graph API (outbound). |
| `WHATSAPP_PHONE_NUMBER_ID` | Identificador do número remetente (outbound). |
| `WHATSAPP_API_VERSION` | Versão da Graph API; default `v22.0`. |

Segredos por ambiente, nunca versionados (mesma política de `OPENAI_API_KEY` e
`WHATSAPP_SIMULACAO_SECRET`).

---

## 9. Mensagens não-texto e statuses

- **Statuses** (entrega/leitura) e **payloads malformados/vazios** → `ack 200`, sem
  processamento.
- **Mensagens não-texto** (áudio, imagem, figurinha, etc.) → o processador envia uma
  orientação curta, por exemplo: *"Por ora só entendo texto — ex.: 'gastei 50 no
  mercado'."* Isso dá feedback ao usuário e já exercita o caminho de outbound. A mensagem
  fica numa constante do serviço, ao lado das demais (`_MSG_*`).

---

## 10. Modelo de dados / migration

Uma migration nova (DDL à mão via `op.execute`, no padrão do projeto):

- Cria a tabela global `mensagens_whatsapp_processadas` (seção 5), **sem RLS**.
- Cria a função SECURITY DEFINER `whatsapp_registrar_mensagem(text) RETURNS boolean` com
  `search_path` fixo, `REVOKE ALL FROM PUBLIC`, `GRANT EXECUTE TO financas_app`.
- `downgrade` derruba função e tabela.

Nenhuma tabela existente é alterada. As tabelas do canal (`canais_whatsapp`,
`codigos_pareamento`, `conversas_bot`) e as funções pré-tenant permanecem intactas.

---

## 11. Testes (TDD) e critério de pronto

Cobertura por unidade bem-delimitada:

- **Verificação GET:** token correto → devolve o `challenge` (200); token errado → `403`.
- **Assinatura HMAC:** válida → processa; inválida → `403`; header ausente → `403`.
- **Parse (`extrair_eventos`):** texto → um `MensagemInbound`; status → lista vazia;
  não-texto → item com `tipo` e `texto=None`; malformado → lista vazia (não levanta);
  múltiplas mensagens numa entry → todas.
- **Dedupe:** mesmo `message_id` duas vezes → `whatsapp_registrar_mensagem` retorna
  `true` depois `false`; só um processamento agendado.
- **Emissor:** `EmissorGraphApi` monta URL/headers/corpo corretos (via mock de `httpx`);
  `EmissorFake` registra o envio.
- **Processador:** para texto, chama `processar_mensagem` e emite a resposta retornada;
  para não-texto, emite a orientação e não chama o cérebro.
- **Desacoplamento:** onboarding (e `/simulacao`) funciona **sem `OPENAI_API_KEY`** — o
  extrator não é instanciado no ramo de onboarding.
- **Smoke local:** `curl` com um payload real da Meta simulado + `X-Hub-Signature-256`
  calculado com um `WHATSAPP_APP_SECRET` de teste → `200`; com `EmissorFake`/log,
  confirmar a resposta correta ao número.

**Definição de pronto:** suíte backend inteira verde (`docker compose exec -T backend
pytest -q`) + smoke local descrito acima, **sem** tocar em credenciais reais da Meta.

---

## 12. Segurança

- **Assinatura obrigatória** no inbound: nenhum corpo é processado sem HMAC válido
  (`compare_digest`, resistente a timing). Sem `WHATSAPP_APP_SECRET` configurado, o
  endpoint rejeita todo POST (`403`), *fail-closed*.
- **Verify token** compartilhado no GET de subscrição.
- **Função SECURITY DEFINER** de deduplicação blindada como as demais: `search_path`
  fixo, sem SQL dinâmico, `REVOKE PUBLIC`, `GRANT financas_app`.
- **Tabela de dedupe sem dados sensíveis** (apenas ids opacos), por isso a ausência de
  RLS é segura.
- **Segredos por ambiente**, nunca versionados.
- O webhook é público e **não** é bloqueado em produção (ao contrário do `/simulacao`); a
  autenticação é a própria assinatura da Meta.

---

## 13. Próximas fatias (contexto)

- **2b — Robustez/antiabuso:** rate limiting por telefone, TTL/limpeza do dedupe,
  retry/*at-least-once*, tipos de mídia, observabilidade, nuances da janela de 24h.
- **2c — Conta/categoria por menção:** o contrato do Extrator ganha o campo de conta; o
  LLM passa a poder escolher a conta e a categoria mencionadas, com resolução por nome e
  tratamento de ambiguidade.
- **Operacional:** conta de negócios, número verificado, verify token de produção,
  revisão de app; ligar o webhook a um endpoint público (túnel em dev) e preencher
  `NEXT_PUBLIC_WHATSAPP_NUMERO` no frontend.
