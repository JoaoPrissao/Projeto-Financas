# Conectar WhatsApp — Frontend (Fatia 1b)

**Data:** 2026-07-17
**Status:** design aprovado, aguardando implementação
**Escopo desta fase:** Fatia 1b — a interface de onboarding do bot de WhatsApp, em
**Configurações**: escolher a conta padrão, gerar o código de pareamento, exibir código +
validade, detectar a conexão e desparear. Consome os endpoints já entregues na Fatia 1a
(backend, PR #1, mergeado).

Continuação de `docs/design/2026-07-16-registro-transacoes-whatsapp-design.md` (Fase 1).

---

## 1. Objetivo e contexto

A Fatia 1a entregou o "cérebro" (extração por LLM + confirmação) e o onboarding no
backend, exercitados por um canal simulado. Falta a interface do onboarding — a única
parte do fluxo que o usuário opera diretamente no app.

O pareamento existe porque uma mensagem que chega pelo canal só carrega **telefone +
texto**. Num app multi-tenant com RLS, o telefone sozinho não diz **de quem** é a
mensagem nem **em qual conta** gravar. O pareamento cria o mapa `telefone → tenant +
conta padrão`, feito **uma vez**; depois disso toda mensagem daquele número é roteada
automaticamente. O código de 6 dígitos é a prova de posse do número: gerado no app
(prova que é a conta do usuário) e enviado pelo WhatsApp (prova que ele controla o
número).

**Ressalva de fase:** na Fase 1 ainda **não existe** um número real do bot (isso é a Fase
2 — webhook da Meta). Esta tela entrega o onboarding e fica pronta para a Fase 2 sem
mudança de regra; o ciclo real é demonstrável via canal simulado.

### O que entra (Fatia 1b)

- Nova seção **Configurações** no app (rota `/configuracoes`), com o card **Conectar
  WhatsApp**.
- Escolher a conta padrão do canal e **gerar** o código de pareamento (validade 10 min).
- Exibir o código, a contagem regressiva de validade e a instrução de envio.
- **Detectar a conexão** por polling automático do status.
- Exibir o estado **conectado** (número mascarado + conta) e **desparear**.

### O que fica de fora (registro explícito, YAGNI)

- Editar a conta padrão sem desparear (trocar de conta = desparear e parear de novo).
- Push/WebSocket para status (polling curto basta; ver §7).
- Histórico de pareamentos, múltiplos números por tenant.
- Deep-link/número real do bot fora do que a env var opcional fornece (Fase 2).
- Rate limiting/antiabuso no front (Fase 2, junto do webhook real).

---

## 2. Decisões travadas

Confirmadas no brainstorming; não re-discutir sem motivo:

1. **Navegação:** hub `/configuracoes` novo no menu lateral (ícone Settings), hoje com só
   o card Conectar WhatsApp, pronto para crescer (perfil, preferências no futuro).
2. **Detecção da conexão:** **polling automático** do `GET /whatsapp/canal` enquanto o
   código está válido (Abordagem A, §3).
3. **Modo demo (mock):** **vínculo de exemplo** — a tela abre em `conectado` com
   telefone/conta fake mascarados, para ilustrar a UI sem backend. Ações no demo são
   visuais e não persistem.
4. **Destino do código:** número via env var opcional `NEXT_PUBLIC_WHATSAPP_NUMERO`. Se
   preenchida (Fase 2) → mostra o número + botão "abrir conversa"; se vazia (Fase 1) →
   instrução genérica ("envie no WhatsApp do assistente").
5. **Máscara de privacidade:** telefone mascarado quando conectado
   (ex.: `+55 11 9****-**89`).

---

## 3. Arquitetura: como o polling client-side chama o backend autenticado (Abordagem A)

O `access_token` fica em cookie **httpOnly**, lido só no servidor (`obterSessaoAtual`). Um
componente client (que roda o timer) não lê esse token nem chama o backend direto. A ponte
é uma **Server Action**:

- O client chama, no `setInterval`, a server action `verificarStatusCanalAction()`; ela
  roda no server, lê a sessão e chama `GET /whatsapp/canal` pela `fonteDados`.
- Geração e desparear são outras duas server actions, no molde de `contas/actions.ts`.

**Por que A e não um route handler interno (`/api/...` + fetch client):** A reusa
exatamente o padrão do projeto (`actions.ts` + `obterSessaoAtual` + `fonteDados`), mantém o
token no server e cria menos superfície. O "custo" (cada poll é um POST de server action,
serializado por navegador) é irrelevante nessa escala.

**Escala:** o polling só roda na janela de onboarding (entre gerar o código e conectar/
expirar), que é um evento raro por usuário. 1 req/4s por pessoa pareando; mesmo 100
pareamentos simultâneos = ~25 req/s de um `SELECT` indexado — trivial. A carga real de
escala do produto vem do webhook + LLM na Fase 2 (onde entra o rate limiting), não deste
polling.

---

## 4. Arquivos e componentes

```
frontend/src/
├─ app/configuracoes/
│   ├─ page.tsx          [novo] server: GET /canal inicial + listarContas (paralelo),
│   │                            resolve conta_padrao_id → nome, lê NEXT_PUBLIC_WHATSAPP_NUMERO,
│   │                            monta <AppShell ativo="configuracoes">. Sem lógica de UI.
│   ├─ actions.ts        [novo] gerarCodigoPareamentoAction / verificarStatusCanalAction /
│   │                            desparearWhatsappAction. Ponte server-side (token httpOnly).
│   ├─ loading.tsx       [novo] skeleton (padrão das outras rotas)
│   └─ error.tsx         [novo] boundary (padrão das outras rotas)
│
├─ components/
│   ├─ layout/app-shell.tsx        [editar] +item "Configuracoes" (ícone Settings) +
│   │                                        "configuracoes" no tipo RotaAtiva
│   └─ whatsapp/
│       └─ conectar-whatsapp.tsx   [novo] client: máquina de estados da UI, orquestra
│                                          geração + polling + desparear. Reusa components/ui.
│
├─ lib/fontes-dados/
│   ├─ tipos.ts          [editar] +obterCanalWhatsapp / parearWhatsapp / desparearWhatsapp
│   ├─ api.ts            [editar] fonteDadosApi: fetch p/ /whatsapp/canal|parear (DELETE canal)
│   └─ mock.ts           [editar] fonteDadosMock: vínculo de exemplo (conectado fake)
│
└─ types/financeiro.ts   [editar] +CanalWhatsapp, +CodigoPareamento
```

**Responsabilidades (uma coisa cada):**

- **`page.tsx`** — só busca dados no server e injeta no client (`{ statusInicial, contas,
  numeroBot }`).
- **`conectar-whatsapp.tsx`** — só a máquina de estados visual + orquestração (chama as
  actions, roda o timer). Se crescer, os três estados viram subcomponentes de apresentação
  puros na mesma pasta.
- **`actions.ts`** — a ponte server-side; espelha `contas/actions.ts` no tratamento de
  401/403.
- **`fontes-dados/*`** — única camada que conhece HTTP; `api` fala com o backend, `mock`
  devolve o vínculo de exemplo. O resto da tela é agnóstico ao modo.

**Convenções seguidas:** pt-br em nomes; `AppShell` com `ativo`; server actions retornando
`{ erro? }`; `comAuthOuLogin`/redirect em 401/403; primitivos de `components/ui`; testes
co-locados (`*.test.tsx`).

---

## 5. Contrato de dados

### 5.1 Endpoints consumidos (Fatia 1a, prefixo `/api/v1`, encapsulados em `fonteDados`)

| Endpoint | Request | Response |
|---|---|---|
| `POST /whatsapp/parear` | `{ conta_padrao_id }` | `201 { codigo, expira_em }` — 404 se a conta não é do tenant |
| `GET /whatsapp/canal` | — | `{ conectado, telefone?, conta_padrao_id?, ativo? }` |
| `DELETE /whatsapp/canal` | — | `204` (idempotente) |

O `GET /canal` devolve `conta_padrao_id`, **não** o nome da conta — a tela cruza com
`listarContas()` para exibir algo legível. Não há endpoint de "conectou": a tela descobre
refazendo o `GET /canal` (polling).

### 5.2 Tipos novos (`types/financeiro.ts`)

```ts
export type CanalWhatsapp = {
  conectado: boolean;
  telefone?: string;
  conta_padrao_id?: string;
  ativo?: boolean;
};

export type CodigoPareamento = {
  codigo: string;
  expira_em: string; // ISO 8601 (timestamptz)
};
```

### 5.3 Interface `FonteDados` (`fontes-dados/tipos.ts`)

```ts
obterCanalWhatsapp: (accessToken?: string) => Promise<CanalWhatsapp>;
parearWhatsapp: (contaPadraoId: string, accessToken?: string) => Promise<CodigoPareamento>;
desparearWhatsapp: (accessToken?: string) => Promise<void>;
```

- **`api`** — `fetchJson` para `/whatsapp/canal` (GET), `/whatsapp/parear` (POST body
  `{ conta_padrao_id }`), `/whatsapp/canal` (DELETE, sem corpo de resposta → não faz
  `.json()`).
- **`mock`** — `obterCanalWhatsapp` devolve o vínculo de exemplo (`conectado: true`,
  telefone/conta fake); `parearWhatsapp` devolve código fake com `expira_em` futuro;
  `desparearWhatsapp` no-op.

---

## 6. Máquina de estados da UI e layout

```
        (server: GET /canal)
                │
      conectado?├── não ──► DESCONECTADO
                │              │ gerar código (OK)
                └── sim ──►    ▼
                CONECTADO   CODIGO_GERADO ──(polling vê conectado)──► CONECTADO
                   ▲           │  │
                   │           │  └─(expira_em passou)──► CODIGO_EXPIRADO
                   │           │                              │ gerar novo
       desparear ──┘           └──────────────◄──────────────┘
```

Estado discriminado no client: `desconectado | codigo_gerado | codigo_expirado |
conectado`. Estado inicial vem do server (`statusInicial.conectado`).

**Desconectado** — escolhe a conta e gera:
```
┌─ Conectar WhatsApp ──────────────────────────────┐
│ Registre gastos mandando mensagem no WhatsApp.    │
│ Gere um código e envie pelo WhatsApp do bot pra   │
│ ligar seu número a esta conta.                    │
│                                                   │
│  Lançamentos entram na conta                      │
│  [ Conta corrente                    ▾ ]  (select)│
│                       [ Gerar código ]            │
└───────────────────────────────────────────────────┘
```

**Código gerado** — mostra código, countdown e polla:
```
┌─ Conectar WhatsApp ──────────────────────────────┐
│ Envie este código no WhatsApp do bot:             │
│              4 8 3 9 2 0                           │
│  ⏱ expira em 9:58        ● aguardando conexão…    │
│  [ abrir conversa ]  ← só se número configurado    │
│  senão: "envie no WhatsApp do assistente"         │
│                                        [ cancelar ]│
└───────────────────────────────────────────────────┘
```

**Código expirado**:
```
┌─ Conectar WhatsApp ──────────────────────────────┐
│  ⚠ O código expirou sem conectar.                 │
│                       [ gerar novo código ]       │
└───────────────────────────────────────────────────┘
```

**Conectado** — status + desparear (confirmação inline):
```
┌─ Conectar WhatsApp ─────────────────  ● Conectado ┐
│  Número:  +55 11 9****-**89   (mascarado)         │
│  Lançamentos entram em:  Conta corrente           │
│                                    [ Desconectar ] │
└───────────────────────────────────────────────────┘
   Desconectar → "Desconectar? Você para de registrar
   por mensagem até parear de novo."
   [ cancelar ]  [ sim, desconectar ]
```

---

## 7. Fluxo de dados

- **Server (`page.tsx`)** — `GET /canal` + `listarContas` em paralelo; resolve
  `conta_padrao_id → nome`; lê `NEXT_PUBLIC_WHATSAPP_NUMERO`; injeta `{ statusInicial,
  contas, numeroBot }` no client.
- **Gerar** — `useActionState` → `gerarCodigoPareamentoAction(contaId)` → `{ codigo,
  expira_em }` → entra em `codigo_gerado` e liga o polling.
- **Polling (Abordagem A)** — `setInterval(4s)` → `verificarStatusCanalAction()`.
  Salvaguardas: **para em `expira_em`**; **pausa em aba oculta** (`visibilitychange`);
  **`clearInterval` no unmount**. Detectou `conectado` → para e transiciona.
- **Desparear** — `desparearWhatsappAction()` → `revalidatePath('/configuracoes')` → volta
  a `desconectado`.
- **Modo demo (mock)** — `fonteDadosMock` devolve o vínculo de exemplo (abre em
  `conectado`); ações são visuais e não persistem (recarregar volta ao exemplo).

---

## 8. Erros e edge cases

| Situação | Comportamento |
|---|---|
| **401/403** em qualquer action | Para o polling e redireciona ao login (padrão `comAuthOuLogin` / `contas/actions.ts`) |
| **Erro ao gerar** (404 conta, rede) | Mensagem inline no card (`{ erro }`), continua em `desconectado`, não liga polling |
| **Erro transitório no poll** (rede/500) | Silencioso: ignora o tick, tenta no próximo. Só para em auth-error ou `expira_em` |
| **Tenant sem contas** | Aviso "crie uma conta antes de conectar" + link `/contas`; botão gerar desabilitado |
| **Código expira com aba oculta** | Ao voltar (`visibilitychange`): `now > expira_em` → `codigo_expirado`; senão retoma + poll imediato |
| **Conta padrão apagada após parear** | Nome não encontrado → fallback ("conta removida") em vez de quebrar |
| **DELETE sem vínculo** | 204 idempotente → action trata como sucesso |
| **Countdown** | `expira_em` (UTC) − `now()`, formatado `mm:ss`; zera → `codigo_expirado` |

---

## 9. Verificação

**Testes (co-locados, Vitest + Testing Library — padrão do projeto):**

- **`conectar-whatsapp.test.tsx`** (actions mockadas, `vi.useFakeTimers`): desconectado →
  gerar → código + countdown; polling vê conectado → `conectado`; `expira_em` no passado →
  `codigo_expirado`; desparear com confirmação → `desconectado`; sem contas → aviso + botão
  desabilitado; telefone mascarado no estado conectado.
- **`actions.test.ts`**: as 3 actions — sucesso; 401/403 redireciona; erro de API vira
  `{ erro }`. Mock de `fonteDados` e `obterSessaoAtual`.
- **`fontes-dados`**: novos métodos no `api` (fetch mockado: URL/headers/método) e no
  `mock` (vínculo de exemplo). Segue `financeiro.test.ts` / `fonte-dados.test.ts`.
- **`app-shell.test.tsx`** (já existe): cobrir o novo item "Configuracoes".

**Critério de pronto:** `npm run lint` + `npm test` verdes no frontend; tela navegável nos
dois modos (demo abre conectado; api faz o ciclo gerar → polling → conectado → desparear).
Smoke manual do ciclo real (com backend rodando) é opcional e fora do CI.

---

## 10. Fatiamento e próximos passos

Esta é a **Fatia 1b**. Depois dela, a Fase 1 (cérebro + onboarding, canal simulado) está
completa ponta a ponta.

**Fase 2 (futuro, fora deste design):** webhook real da Meta Cloud API (verificação de
assinatura) alimentando o mesmo serviço de conversa; `NEXT_PUBLIC_WHATSAPP_NUMERO`
preenchido com o número real (ativa o botão "abrir conversa"); rate limiting; conta/
categoria mencionadas reconhecidas pelo LLM.
