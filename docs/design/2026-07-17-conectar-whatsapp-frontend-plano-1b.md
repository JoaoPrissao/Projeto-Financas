# Conectar WhatsApp (Fatia 1b) — Plano de Implementação

**Objetivo:** Entregar a tela "Conectar WhatsApp" em uma nova seção `/configuracoes`, que
gera o código de pareamento, detecta a conexão por polling e permite desparear, consumindo
os endpoints já existentes no backend (`/whatsapp/*`).

**Arquitetura:** Página server component busca o status inicial + contas e injeta num
componente client que roda a máquina de estados da UI. O polling e as mutações passam por
**server actions** (o `access_token` fica em cookie httpOnly, lido só no server). A camada
`fonteDados` (api + mock) é a única que conhece HTTP.

**Stack:** Next.js 15 (App Router, React 19, server actions), TypeScript, Tailwind,
Vitest + Testing Library. Referência de design:
`docs/design/2026-07-17-conectar-whatsapp-frontend-design.md`.

**Execução:** implementar tarefa a tarefa com TDD (escrever o teste que falha → rodar e ver
falhar → implementação mínima → rodar e ver passar → commit). Marque cada `- [ ]` ao
concluir.

## Restrições globais

- **Diretório dos comandos:** todos os comandos `npm` rodam em `frontend/`.
- **Rodar um arquivo de teste:** `npm test -- <caminho/relativo/ao/frontend>`.
- **Lint:** `npm run lint`. **Build:** `npm run build`.
- **Idioma:** símbolos, arquivos e textos de UI em português brasileiro (seguir o código
  existente).
- **Padrões do repo (obrigatórios):** server actions retornam `{ erro?: string }`;
  redirecionar para `/login` em `ErroApi` 401/403 (molde de `app/contas/actions.ts`);
  usar `fonteDados` para todo acesso a dados; testes co-locados (`*.test.tsx` /
  `*.test.ts`).
- **Endpoints backend:** prefixo `/api/v1`, já resolvido por `montarUrlApi`. A tela usa
  `POST /whatsapp/parear` `{ conta_padrao_id }` → `{ codigo, expira_em }`;
  `GET /whatsapp/canal` → `{ conectado, telefone?, conta_padrao_id?, ativo? }`;
  `DELETE /whatsapp/canal` → `204`.
- **Env var:** `NEXT_PUBLIC_WHATSAPP_NUMERO` (opcional; vazia na Fase 1).
- **Commits:** Conventional Commits neutro, autoria do repositório. Um commit por tarefa.

---

### Task 1: Camada de dados do canal de WhatsApp (`fonteDados`)

**Files:**
- Modify: `frontend/src/types/financeiro.ts` (append de tipos)
- Modify: `frontend/src/lib/fontes-dados/tipos.ts` (interface `FonteDados`)
- Modify: `frontend/src/lib/fontes-dados/api.ts` (impl `fonteDadosApi` + helper sem corpo)
- Modify: `frontend/src/lib/fontes-dados/mock.ts` (impl `fonteDadosMock`)
- Test: `frontend/src/lib/fontes-dados/fonte-dados.test.ts` (append)

**Interfaces:**
- Produces:
  - `type CanalWhatsapp = { conectado: boolean; telefone?: string; conta_padrao_id?: string; ativo?: boolean }`
  - `type CodigoPareamento = { codigo: string; expira_em: string }`
  - `fonteDados.obterCanalWhatsapp(accessToken?: string): Promise<CanalWhatsapp>`
  - `fonteDados.parearWhatsapp(contaPadraoId: string, accessToken?: string): Promise<CodigoPareamento>`
  - `fonteDados.desparearWhatsapp(accessToken?: string): Promise<void>`

- [ ] **Step 1: Escrever os testes que falham**

Append em `frontend/src/lib/fontes-dados/fonte-dados.test.ts`.

Dentro do `describe("fonteDadosMock", ...)`:

```ts
  it("retorna vinculo de exemplo do canal de whatsapp", async () => {
    const canal = await fonteDadosMock.obterCanalWhatsapp();
    expect(canal.conectado).toBe(true);
    expect(canal.telefone).toEqual(expect.any(String));
    expect(canal.conta_padrao_id).toBe("conta-corrente");
  });

  it("gera codigo de pareamento fake com validade futura", async () => {
    const codigo = await fonteDadosMock.parearWhatsapp("conta-corrente");
    expect(codigo.codigo).toMatch(/^\d{6}$/);
    expect(new Date(codigo.expira_em).getTime()).toBeGreaterThan(Date.now());
  });
```

Dentro do `describe("fetchJson via fonteDadosApi", ...)`:

```ts
  it("busca GET /whatsapp/canal com o token da sessao", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ conectado: false }), { status: 200 }),
    );

    await fonteDadosApi.obterCanalWhatsapp("token-api");

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/whatsapp/canal",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer token-api" }),
      }),
    );
  });

  it("envia POST /whatsapp/parear com token e conta_padrao_id", async () => {
    const resposta = { codigo: "123456", expira_em: "2026-07-17T12:00:00Z" };
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(resposta), { status: 201 }),
    );

    await expect(
      fonteDadosApi.parearWhatsapp("conta-9", "token-api"),
    ).resolves.toEqual(resposta);

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/whatsapp/parear",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ conta_padrao_id: "conta-9" }),
        headers: expect.objectContaining({
          Authorization: "Bearer token-api",
          "Content-Type": "application/json",
        }),
      }),
    );
  });

  it("envia DELETE /whatsapp/canal sem exigir corpo na resposta", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(null, { status: 204 }),
    );

    await expect(
      fonteDadosApi.desparearWhatsapp("token-api"),
    ).resolves.toBeUndefined();

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/whatsapp/canal",
      expect.objectContaining({
        method: "DELETE",
        headers: expect.objectContaining({ Authorization: "Bearer token-api" }),
      }),
    );
  });
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `npm test -- src/lib/fontes-dados/fonte-dados.test.ts`
Expected: FAIL (métodos `obterCanalWhatsapp`/`parearWhatsapp`/`desparearWhatsapp` não existem).

- [ ] **Step 3: Adicionar os tipos**

Append em `frontend/src/types/financeiro.ts`:

```ts
export type CanalWhatsapp = {
  conectado: boolean;
  telefone?: string;
  conta_padrao_id?: string;
  ativo?: boolean;
};

export type CodigoPareamento = {
  codigo: string;
  expira_em: string; // ISO 8601 (timestamptz do backend)
};
```

- [ ] **Step 4: Declarar os métodos na interface**

Em `frontend/src/lib/fontes-dados/tipos.ts`, adicionar `CanalWhatsapp, CodigoPareamento`
ao import de `@/types/financeiro` e, ao final do type `FonteDados`, antes do `}`:

```ts
  obterCanalWhatsapp: (accessToken?: string) => Promise<CanalWhatsapp>;
  parearWhatsapp: (
    contaPadraoId: string,
    accessToken?: string,
  ) => Promise<CodigoPareamento>;
  desparearWhatsapp: (accessToken?: string) => Promise<void>;
```

- [ ] **Step 5: Implementar no `fonteDadosApi` (com helper para resposta sem corpo)**

Em `frontend/src/lib/fontes-dados/api.ts`:

1. Adicionar `CanalWhatsapp, CodigoPareamento` ao import de `@/types/financeiro`.

2. Extrair o tratamento de erro do `fetchJson` para um helper reutilizável. Substituir o
bloco `if (!resposta.ok) { ... }` de dentro do `fetchJson` por uma chamada ao helper e
adicionar o helper + a função `fetchSemCorpo` logo após o `fetchJson`:

```ts
async function lancarSeErroApi(resposta: Response, caminho: string): Promise<void> {
  if (resposta.ok) {
    return;
  }
  const corpo = await resposta.json().catch(() => null);
  const detail =
    corpo && typeof corpo === "object" && "detail" in corpo ? corpo.detail : null;
  const mensagem =
    typeof detail === "string"
      ? detail
      : `Erro ${resposta.status} ao chamar ${caminho}.`;
  throw new ErroApi(resposta.status, mensagem);
}

async function fetchSemCorpo(
  caminho: string,
  opcoes: RequestInit & { accessToken?: string } = {},
): Promise<void> {
  const { accessToken, headers, ...requestInit } = opcoes;
  const resposta = await fetch(montarUrlApi(caminho), {
    ...requestInit,
    signal: AbortSignal.timeout(TIMEOUT_MS),
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...headers,
    },
  });
  await lancarSeErroApi(resposta, caminho);
}
```

O corpo do `fetchJson` fica assim (a parte após o `fetch`):

```ts
  await lancarSeErroApi(resposta, caminho);
  return resposta.json() as Promise<T>;
```

3. Adicionar ao objeto `fonteDadosApi` (antes do `}` final):

```ts
  async obterCanalWhatsapp(accessToken) {
    return fetchJson<CanalWhatsapp>("/whatsapp/canal", { accessToken });
  },
  async parearWhatsapp(contaPadraoId, accessToken) {
    return fetchJson<CodigoPareamento>("/whatsapp/parear", {
      method: "POST",
      body: JSON.stringify({ conta_padrao_id: contaPadraoId }),
      accessToken,
    });
  },
  async desparearWhatsapp(accessToken) {
    await fetchSemCorpo("/whatsapp/canal", { method: "DELETE", accessToken });
  },
```

- [ ] **Step 6: Implementar no `fonteDadosMock` (vínculo de exemplo)**

Em `frontend/src/lib/fontes-dados/mock.ts`, adicionar ao objeto `fonteDadosMock` (antes do
`}` final). `contasMock` já está importado:

```ts
  async obterCanalWhatsapp() {
    return {
      conectado: true,
      telefone: "5511990001122",
      conta_padrao_id: contasMock[0]?.id,
      ativo: true,
    };
  },
  async parearWhatsapp() {
    return {
      codigo: "483920",
      expira_em: new Date(Date.now() + 10 * 60 * 1000).toISOString(),
    };
  },
  async desparearWhatsapp() {
    // Demo: sem persistência.
  },
```

- [ ] **Step 7: Rodar e ver passar**

Run: `npm test -- src/lib/fontes-dados/fonte-dados.test.ts`
Expected: PASS (todos os testes, incluindo os existentes).

- [ ] **Step 8: Commit**

```bash
git add frontend/src/types/financeiro.ts frontend/src/lib/fontes-dados/
git commit -m "feat: camada de dados do canal de whatsapp no frontend"
```

---

### Task 2: Server actions de pareamento

**Files:**
- Create: `frontend/src/app/configuracoes/actions.ts`
- Test: `frontend/src/app/configuracoes/actions.test.ts`

**Interfaces:**
- Consumes: `fonteDados.{parearWhatsapp, obterCanalWhatsapp, desparearWhatsapp}`,
  `ErroApi`, `obterSessaoAtual`.
- Produces:
  - `type EstadoGerarCodigo = { codigo?: CodigoPareamento; erro?: string }`
  - `gerarCodigoPareamentoAction(estadoAnterior: EstadoGerarCodigo, formData: FormData): Promise<EstadoGerarCodigo>`
  - `verificarStatusCanalAction(): Promise<CanalWhatsapp>`
  - `desparearWhatsappAction(): Promise<void>`

- [ ] **Step 1: Escrever os testes que falham**

Create `frontend/src/app/configuracoes/actions.test.ts`:

```ts
import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import {
  desparearWhatsappAction,
  gerarCodigoPareamentoAction,
  verificarStatusCanalAction,
} from "./actions";

vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

vi.mock("next/navigation", () => ({
  redirect: vi.fn((destino: string) => {
    throw new Error(`NEXT_REDIRECT:${destino}`);
  }),
}));

vi.mock("@/lib/auth/sessao", () => ({ obterSessaoAtual: vi.fn() }));

vi.mock("@/lib/fontes-dados", () => ({
  fonteDados: {
    parearWhatsapp: vi.fn(),
    obterCanalWhatsapp: vi.fn(),
    desparearWhatsapp: vi.fn(),
  },
}));

function formConta(id: string) {
  const formData = new FormData();
  formData.set("conta_padrao_id", id);
  return formData;
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(obterSessaoAtual).mockResolvedValue({
    access_token: "token-api",
    refresh_token: "refresh-api",
  });
});

describe("gerarCodigoPareamentoAction", () => {
  it("gera o codigo com a conta escolhida e o token da sessao", async () => {
    vi.mocked(fonteDados.parearWhatsapp).mockResolvedValue({
      codigo: "483920",
      expira_em: "2026-07-17T12:10:00Z",
    });

    await expect(
      gerarCodigoPareamentoAction({}, formConta("conta-9")),
    ).resolves.toEqual({
      codigo: { codigo: "483920", expira_em: "2026-07-17T12:10:00Z" },
    });
    expect(fonteDados.parearWhatsapp).toHaveBeenCalledWith("conta-9", "token-api");
  });

  it("retorna erro quando nenhuma conta foi escolhida", async () => {
    await expect(
      gerarCodigoPareamentoAction({}, formConta("")),
    ).resolves.toEqual({ erro: "Escolha a conta onde os lançamentos entram." });
    expect(fonteDados.parearWhatsapp).not.toHaveBeenCalled();
  });

  it("retorna erro de API para o estado do formulario", async () => {
    vi.mocked(fonteDados.parearWhatsapp).mockRejectedValue(
      new ErroApi(404, "Conta não encontrada."),
    );

    await expect(
      gerarCodigoPareamentoAction({}, formConta("conta-9")),
    ).resolves.toEqual({ erro: "Conta não encontrada." });
    expect(redirect).not.toHaveBeenCalled();
  });

  it("redireciona para login quando a API recusa a sessao", async () => {
    vi.mocked(fonteDados.parearWhatsapp).mockRejectedValue(
      new ErroApi(401, "nao autorizado"),
    );

    await expect(
      gerarCodigoPareamentoAction({}, formConta("conta-9")),
    ).rejects.toThrow("NEXT_REDIRECT:/login");
    expect(redirect).toHaveBeenCalledWith("/login");
  });
});

describe("verificarStatusCanalAction", () => {
  it("retorna o status do canal com o token da sessao", async () => {
    vi.mocked(fonteDados.obterCanalWhatsapp).mockResolvedValue({
      conectado: true,
      telefone: "5511990001122",
      conta_padrao_id: "conta-9",
      ativo: true,
    });

    await expect(verificarStatusCanalAction()).resolves.toMatchObject({
      conectado: true,
    });
    expect(fonteDados.obterCanalWhatsapp).toHaveBeenCalledWith("token-api");
  });

  it("redireciona para login em erro de autenticacao", async () => {
    vi.mocked(fonteDados.obterCanalWhatsapp).mockRejectedValue(
      new ErroApi(403, "proibido"),
    );

    await expect(verificarStatusCanalAction()).rejects.toThrow(
      "NEXT_REDIRECT:/login",
    );
  });
});

describe("desparearWhatsappAction", () => {
  it("despareia e revalida a pagina de configuracoes", async () => {
    vi.mocked(fonteDados.desparearWhatsapp).mockResolvedValue();

    await desparearWhatsappAction();

    expect(fonteDados.desparearWhatsapp).toHaveBeenCalledWith("token-api");
    expect(revalidatePath).toHaveBeenCalledWith("/configuracoes");
  });

  it("redireciona para login em erro de autenticacao", async () => {
    vi.mocked(fonteDados.desparearWhatsapp).mockRejectedValue(
      new ErroApi(401, "nao autorizado"),
    );

    await expect(desparearWhatsappAction()).rejects.toThrow(
      "NEXT_REDIRECT:/login",
    );
  });
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `npm test -- src/app/configuracoes/actions.test.ts`
Expected: FAIL (`./actions` não existe).

- [ ] **Step 3: Implementar as actions**

Create `frontend/src/app/configuracoes/actions.ts`:

```ts
"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import type { CanalWhatsapp, CodigoPareamento } from "@/types/financeiro";

export type EstadoGerarCodigo = {
  codigo?: CodigoPareamento;
  erro?: string;
};

function ehErroDeAuth(erro: unknown): boolean {
  return erro instanceof ErroApi && (erro.status === 401 || erro.status === 403);
}

export async function gerarCodigoPareamentoAction(
  _estadoAnterior: EstadoGerarCodigo,
  formData: FormData,
): Promise<EstadoGerarCodigo> {
  const sessao = await obterSessaoAtual();
  const contaPadraoId = String(formData.get("conta_padrao_id") ?? "").trim();
  if (!contaPadraoId) {
    return { erro: "Escolha a conta onde os lançamentos entram." };
  }

  try {
    const codigo = await fonteDados.parearWhatsapp(
      contaPadraoId,
      sessao?.access_token,
    );
    return { codigo };
  } catch (erro) {
    if (ehErroDeAuth(erro)) {
      redirect("/login");
    }
    return {
      erro:
        erro instanceof Error ? erro.message : "Não foi possível gerar o código.",
    };
  }
}

export async function verificarStatusCanalAction(): Promise<CanalWhatsapp> {
  const sessao = await obterSessaoAtual();
  try {
    return await fonteDados.obterCanalWhatsapp(sessao?.access_token);
  } catch (erro) {
    if (ehErroDeAuth(erro)) {
      redirect("/login");
    }
    throw erro;
  }
}

export async function desparearWhatsappAction(): Promise<void> {
  const sessao = await obterSessaoAtual();
  try {
    await fonteDados.desparearWhatsapp(sessao?.access_token);
  } catch (erro) {
    if (ehErroDeAuth(erro)) {
      redirect("/login");
    }
    throw erro;
  }
  revalidatePath("/configuracoes");
}
```

- [ ] **Step 4: Rodar e ver passar**

Run: `npm test -- src/app/configuracoes/actions.test.ts`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/app/configuracoes/actions.ts frontend/src/app/configuracoes/actions.test.ts
git commit -m "feat: server actions de pareamento de whatsapp"
```

---

### Task 3: Componente client `ConectarWhatsapp`

**Files:**
- Create: `frontend/src/components/whatsapp/conectar-whatsapp.tsx`
- Test: `frontend/src/components/whatsapp/conectar-whatsapp.test.tsx`

**Interfaces:**
- Consumes: as três actions da Task 2; `CanalWhatsapp`, `CodigoPareamento`, `Conta`.
- Produces (exports para uso e teste):
  - `ConectarWhatsapp({ statusInicial: CanalWhatsapp; contas: Conta[]; numeroBot?: string })`
  - `CodigoGerado({ codigo: CodigoPareamento; numeroBot?: string; aoConectar: (c: CanalWhatsapp) => void; aoExpirar: () => void })`
  - `Conectado({ canal: CanalWhatsapp; contas: Conta[]; aoDesparear: () => void })`
  - `mascararTelefone(telefone: string): string`

- [ ] **Step 1: Escrever os testes que falham**

Create `frontend/src/components/whatsapp/conectar-whatsapp.test.tsx`:

```tsx
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Conta } from "@/types/financeiro";
import {
  desparearWhatsappAction,
  verificarStatusCanalAction,
} from "@/app/configuracoes/actions";
import {
  CodigoGerado,
  Conectado,
  ConectarWhatsapp,
  mascararTelefone,
} from "./conectar-whatsapp";

vi.mock("@/app/configuracoes/actions", () => ({
  gerarCodigoPareamentoAction: vi.fn(),
  verificarStatusCanalAction: vi.fn(),
  desparearWhatsappAction: vi.fn(),
}));

const contaCorrente: Conta = {
  id: "conta-corrente",
  nome: "Conta corrente",
  tipo: "corrente",
  saldo: 0,
  limite: null,
  dia_fechamento: null,
  dia_vencimento: null,
  ativo: true,
};

afterEach(() => {
  vi.clearAllMocks();
  vi.useRealTimers();
});

describe("mascararTelefone", () => {
  it("mascara o miolo preservando inicio e fim", () => {
    expect(mascararTelefone("5511998887789")).toBe("+5511 *******89");
  });
});

describe("ConectarWhatsapp", () => {
  it("mostra o estado conectado com telefone mascarado e a conta", () => {
    render(
      <ConectarWhatsapp
        statusInicial={{
          conectado: true,
          telefone: "5511998887789",
          conta_padrao_id: "conta-corrente",
          ativo: true,
        }}
        contas={[contaCorrente]}
      />,
    );

    expect(screen.getByText("Conectado")).toBeVisible();
    expect(screen.getByText("+5511 *******89")).toBeVisible();
    expect(screen.getByText("Conta corrente")).toBeVisible();
  });

  it("mostra o select e o botao gerar quando desconectado", () => {
    render(
      <ConectarWhatsapp
        statusInicial={{ conectado: false }}
        contas={[contaCorrente]}
      />,
    );

    expect(
      screen.getByLabelText("Lançamentos entram na conta"),
    ).toHaveAttribute("name", "conta_padrao_id");
    expect(
      screen.getByRole("button", { name: /Gerar código/i }),
    ).toBeVisible();
  });

  it("orienta criar conta quando nao ha contas", () => {
    render(
      <ConectarWhatsapp statusInicial={{ conectado: false }} contas={[]} />,
    );

    expect(screen.getByRole("link", { name: /Contas/i })).toHaveAttribute(
      "href",
      "/contas",
    );
    expect(
      screen.queryByRole("button", { name: /Gerar código/i }),
    ).toBeNull();
  });
});

describe("CodigoGerado", () => {
  it("mostra o codigo e o link de abrir conversa quando ha numero do bot", () => {
    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 600000).toISOString(),
        }}
        numeroBot="5511900000000"
        aoConectar={() => {}}
        aoExpirar={() => {}}
      />,
    );

    expect(screen.getByLabelText("Código 483920")).toBeVisible();
    const link = screen.getByRole("link", { name: /Abrir conversa/i });
    expect(link.getAttribute("href")).toContain("wa.me/5511900000000");
  });

  it("mostra instrucao generica quando nao ha numero do bot", () => {
    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 600000).toISOString(),
        }}
        aoConectar={() => {}}
        aoExpirar={() => {}}
      />,
    );

    expect(screen.getByText(/WhatsApp do assistente/i)).toBeVisible();
    expect(screen.queryByRole("link", { name: /Abrir conversa/i })).toBeNull();
  });

  it("detecta a conexao pelo polling e chama aoConectar", async () => {
    vi.useFakeTimers();
    const aoConectar = vi.fn();
    vi.mocked(verificarStatusCanalAction)
      .mockResolvedValueOnce({ conectado: false })
      .mockResolvedValue({
        conectado: true,
        telefone: "5511998887789",
        conta_padrao_id: "conta-corrente",
        ativo: true,
      });

    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 600000).toISOString(),
        }}
        aoConectar={aoConectar}
        aoExpirar={() => {}}
      />,
    );

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(aoConectar).not.toHaveBeenCalled();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4000);
    });
    expect(aoConectar).toHaveBeenCalledWith(
      expect.objectContaining({ conectado: true, ativo: true }),
    );
  });

  it("chama aoExpirar quando o codigo vence", async () => {
    vi.useFakeTimers();
    const aoExpirar = vi.fn();
    vi.mocked(verificarStatusCanalAction).mockResolvedValue({ conectado: false });

    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 2000).toISOString(),
        }}
        aoConectar={() => {}}
        aoExpirar={aoExpirar}
      />,
    );

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500);
    });
    expect(aoExpirar).toHaveBeenCalled();
  });
});

describe("Conectado", () => {
  it("despareia apos confirmar", async () => {
    vi.mocked(desparearWhatsappAction).mockResolvedValue();
    const aoDesparear = vi.fn();
    const user = userEvent.setup();

    render(
      <Conectado
        canal={{
          conectado: true,
          telefone: "5511998887789",
          conta_padrao_id: "conta-corrente",
          ativo: true,
        }}
        contas={[contaCorrente]}
        aoDesparear={aoDesparear}
      />,
    );

    await user.click(screen.getByRole("button", { name: /^Desconectar$/i }));
    await user.click(screen.getByRole("button", { name: /Sim, desconectar/i }));

    expect(desparearWhatsappAction).toHaveBeenCalled();
    await waitFor(() => expect(aoDesparear).toHaveBeenCalled());
  });
});
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `npm test -- src/components/whatsapp/conectar-whatsapp.test.tsx`
Expected: FAIL (`./conectar-whatsapp` não existe).

- [ ] **Step 3: Implementar o componente**

Create `frontend/src/components/whatsapp/conectar-whatsapp.tsx`:

```tsx
"use client";

import Link from "next/link";
import type { ComponentProps } from "react";
import {
  useActionState,
  useCallback,
  useEffect,
  useState,
  useTransition,
} from "react";
import {
  desparearWhatsappAction,
  gerarCodigoPareamentoAction,
  verificarStatusCanalAction,
  type EstadoGerarCodigo,
} from "@/app/configuracoes/actions";
import type { CanalWhatsapp, CodigoPareamento, Conta } from "@/types/financeiro";

const INTERVALO_POLLING_MS = 4000;
const estadoInicialGerar: EstadoGerarCodigo = {};

type Fase = "desconectado" | "codigo_gerado" | "codigo_expirado" | "conectado";

type Props = {
  statusInicial: CanalWhatsapp;
  contas: Conta[];
  numeroBot?: string;
};

export function mascararTelefone(telefone: string): string {
  const digitos = telefone.replace(/\D/g, "");
  if (digitos.length <= 6) {
    return telefone;
  }
  const inicio = digitos.slice(0, 4);
  const fim = digitos.slice(-2);
  const meio = "*".repeat(digitos.length - 6);
  return `+${inicio} ${meio}${fim}`;
}

function nomeDaConta(contas: Conta[], contaId?: string): string {
  if (!contaId) {
    return "conta padrão";
  }
  return contas.find((conta) => conta.id === contaId)?.nome ?? "conta removida";
}

function BotaoPrimario(props: ComponentProps<"button">) {
  return (
    <button
      {...props}
      className="justify-self-start rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-60"
    />
  );
}

export function ConectarWhatsapp({ statusInicial, contas, numeroBot }: Props) {
  const [canal, setCanal] = useState<CanalWhatsapp>(statusInicial);
  const [fase, setFase] = useState<Fase>(
    statusInicial.conectado ? "conectado" : "desconectado",
  );
  const [estadoGerar, gerarAction, gerando] = useActionState(
    gerarCodigoPareamentoAction,
    estadoInicialGerar,
  );
  const codigo = estadoGerar.codigo;

  useEffect(() => {
    if (codigo) {
      setFase("codigo_gerado");
    }
  }, [codigo]);

  const aoConectar = useCallback((novoCanal: CanalWhatsapp) => {
    setCanal(novoCanal);
    setFase("conectado");
  }, []);

  const aoExpirar = useCallback(() => setFase("codigo_expirado"), []);

  const aoDesparear = useCallback(() => {
    setCanal({ conectado: false });
    setFase("desconectado");
  }, []);

  return (
    <section className="rounded-xl border border-border bg-card p-5 sm:p-6">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Conectar WhatsApp</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Registre gastos mandando mensagem no WhatsApp.
          </p>
        </div>
        {fase === "conectado" ? (
          <span className="inline-flex shrink-0 items-center gap-2 rounded-full border border-primary/30 bg-primary/5 px-3 py-1 text-xs font-bold text-primary">
            <span className="h-2 w-2 rounded-full bg-primary" aria-hidden="true" />
            Conectado
          </span>
        ) : null}
      </header>

      <div className="mt-5">
        {fase === "desconectado" || fase === "codigo_expirado" ? (
          <Desconectado
            contas={contas}
            gerarAction={gerarAction}
            gerando={gerando}
            erro={estadoGerar.erro}
            expirado={fase === "codigo_expirado"}
          />
        ) : null}

        {fase === "codigo_gerado" && codigo ? (
          <CodigoGerado
            codigo={codigo}
            numeroBot={numeroBot}
            aoConectar={aoConectar}
            aoExpirar={aoExpirar}
          />
        ) : null}

        {fase === "conectado" ? (
          <Conectado canal={canal} contas={contas} aoDesparear={aoDesparear} />
        ) : null}
      </div>
    </section>
  );
}

function Desconectado({
  contas,
  gerarAction,
  gerando,
  erro,
  expirado,
}: {
  contas: Conta[];
  gerarAction: (formData: FormData) => void;
  gerando: boolean;
  erro?: string;
  expirado?: boolean;
}) {
  if (contas.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-secondary/40 p-4 text-sm text-muted-foreground">
        Crie uma conta antes de conectar o WhatsApp.{" "}
        <Link href="/contas" className="font-semibold text-primary hover:underline">
          Ir para Contas
        </Link>
      </div>
    );
  }

  return (
    <form action={gerarAction} className="grid gap-4">
      {expirado ? (
        <p className="text-sm font-medium text-[#DE7160]">
          ⚠ O código expirou sem conectar. Gere um novo.
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          Gere um código e envie pelo WhatsApp do bot para ligar seu número a esta
          conta.
        </p>
      )}

      <label className="grid gap-2" htmlFor="conta-padrao-whatsapp">
        <span className="text-sm font-semibold">Lançamentos entram na conta</span>
        <select
          id="conta-padrao-whatsapp"
          name="conta_padrao_id"
          defaultValue={contas[0]?.id}
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        >
          {contas.map((conta) => (
            <option key={conta.id} value={conta.id}>
              {conta.nome}
            </option>
          ))}
        </select>
      </label>

      {erro ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm font-medium text-destructive"
        >
          {erro}
        </p>
      ) : null}

      <BotaoPrimario type="submit" disabled={gerando}>
        {gerando ? "Gerando..." : "Gerar código"}
      </BotaoPrimario>
    </form>
  );
}

export function CodigoGerado({
  codigo,
  numeroBot,
  aoConectar,
  aoExpirar,
}: {
  codigo: CodigoPareamento;
  numeroBot?: string;
  aoConectar: (canal: CanalWhatsapp) => void;
  aoExpirar: () => void;
}) {
  const [restanteMs, setRestanteMs] = useState(() =>
    Math.max(0, new Date(codigo.expira_em).getTime() - Date.now()),
  );

  useEffect(() => {
    const alvo = new Date(codigo.expira_em).getTime();
    const tick = () => {
      const restante = Math.max(0, alvo - Date.now());
      setRestanteMs(restante);
      if (restante <= 0) {
        aoExpirar();
      }
    };
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [codigo.expira_em, aoExpirar]);

  useEffect(() => {
    let ativo = true;
    const verificar = async () => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      try {
        const canal = await verificarStatusCanalAction();
        if (ativo && canal.conectado && canal.ativo) {
          aoConectar(canal);
        }
      } catch {
        // Erro transitório: ignora este tick e tenta no próximo.
      }
    };
    verificar();
    const timer = setInterval(verificar, INTERVALO_POLLING_MS);
    const aoVoltar = () => {
      if (document.visibilityState === "visible") {
        verificar();
      }
    };
    document.addEventListener("visibilitychange", aoVoltar);
    return () => {
      ativo = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", aoVoltar);
    };
  }, [aoConectar]);

  const minutos = Math.floor(restanteMs / 60000);
  const segundos = Math.floor((restanteMs % 60000) / 1000);
  const tempo = `${minutos}:${String(segundos).padStart(2, "0")}`;
  const numeroDigitos = numeroBot?.replace(/\D/g, "");

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        Envie este código no WhatsApp do bot:
      </p>
      <p
        className="text-center font-mono text-4xl font-bold tracking-[0.3em]"
        aria-label={`Código ${codigo.codigo}`}
      >
        {codigo.codigo}
      </p>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="text-muted-foreground">⏱ expira em {tempo}</span>
        <span className="inline-flex items-center gap-2 text-primary" role="status">
          <span
            className="h-2 w-2 animate-pulse rounded-full bg-primary"
            aria-hidden="true"
          />
          aguardando conexão…
        </span>
      </div>
      {numeroDigitos ? (
        <a
          href={`https://wa.me/${numeroDigitos}?text=${encodeURIComponent(codigo.codigo)}`}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex justify-center rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90"
        >
          Abrir conversa
        </a>
      ) : (
        <p className="text-sm text-muted-foreground">
          Envie no WhatsApp do assistente.
        </p>
      )}
    </div>
  );
}

export function Conectado({
  canal,
  contas,
  aoDesparear,
}: {
  canal: CanalWhatsapp;
  contas: Conta[];
  aoDesparear: () => void;
}) {
  const [confirmando, setConfirmando] = useState(false);
  const [pendente, iniciarTransicao] = useTransition();

  const desparear = () => {
    iniciarTransicao(async () => {
      await desparearWhatsappAction();
      aoDesparear();
    });
  };

  return (
    <div className="grid gap-4">
      <dl className="grid gap-2 text-sm">
        <div className="flex items-center justify-between gap-3">
          <dt className="text-muted-foreground">Número</dt>
          <dd className="font-mono">
            {canal.telefone ? mascararTelefone(canal.telefone) : "—"}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-3">
          <dt className="text-muted-foreground">Lançamentos entram em</dt>
          <dd className="font-semibold">
            {nomeDaConta(contas, canal.conta_padrao_id)}
          </dd>
        </div>
      </dl>

      {confirmando ? (
        <div className="grid gap-3 rounded-lg border border-[#DE7160]/35 bg-[#DE7160]/5 p-4">
          <p className="text-sm">
            Desconectar? Você para de registrar por mensagem até parear de novo.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setConfirmando(false)}
              className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-secondary"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={desparear}
              disabled={pendente}
              className="rounded-lg bg-[#DE7160] px-4 py-2 text-sm font-bold text-white transition-opacity hover:opacity-90 disabled:opacity-60"
            >
              {pendente ? "Desconectando..." : "Sim, desconectar"}
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setConfirmando(true)}
          className="justify-self-start rounded-lg border border-border px-4 py-2 text-sm font-semibold hover:bg-secondary"
        >
          Desconectar
        </button>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Rodar e ver passar**

Run: `npm test -- src/components/whatsapp/conectar-whatsapp.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/whatsapp/
git commit -m "feat: componente de conectar whatsapp com polling"
```

---

### Task 4: Item "Configurações" na navegação

**Files:**
- Modify: `frontend/src/components/layout/app-shell.tsx`
- Test: `frontend/src/components/layout/app-shell.test.tsx` (append)

**Interfaces:**
- Produces: `RotaAtiva` passa a aceitar `"configuracoes"`; novo item de menu para
  `/configuracoes`. (A Task 5 depende deste tipo.)

- [ ] **Step 1: Escrever o teste que falha**

Append um `it` dentro do `describe("AppShell", ...)` em
`frontend/src/components/layout/app-shell.test.tsx`:

```tsx
  it("exibe item de navegacao para configuracoes", () => {
    render(
      <AppShell ativo="configuracoes">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(
      screen.getAllByRole("link", { name: /configuracoes/i })[0],
    ).toHaveAttribute("href", "/configuracoes");
  });
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `npm test -- src/components/layout/app-shell.test.tsx`
Expected: FAIL (tipo `RotaAtiva` não aceita `"configuracoes"` / não há link).

- [ ] **Step 3: Adicionar o item e o tipo**

Em `frontend/src/components/layout/app-shell.tsx`:

1. Adicionar `Settings` ao import de `lucide-react` (manter ordem alfabética):

```tsx
import {
  BarChart3,
  Landmark,
  PieChart,
  PlusCircle,
  ReceiptText,
  Settings,
  Wallet,
  WalletCards,
} from "lucide-react";
```

2. Adicionar o item ao final do array `itensNavegacao`:

```tsx
  { href: "/configuracoes", label: "Configuracoes", icon: Settings, id: "configuracoes" },
```

3. Adicionar `"configuracoes"` ao type `RotaAtiva`:

```tsx
type RotaAtiva =
  | "dashboard"
  | "transacoes"
  | "contas"
  | "relatorios"
  | "nova-transacao"
  | "orcamentos"
  | "configuracoes";
```

- [ ] **Step 4: Rodar e ver passar**

Run: `npm test -- src/components/layout/app-shell.test.tsx`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/layout/app-shell.tsx frontend/src/components/layout/app-shell.test.tsx
git commit -m "feat: item de configuracoes na navegacao"
```

---

### Task 5: Página `/configuracoes` (+ loading + error)

**Files:**
- Create: `frontend/src/app/configuracoes/page.tsx`
- Create: `frontend/src/app/configuracoes/loading.tsx`
- Create: `frontend/src/app/configuracoes/error.tsx`

**Interfaces:**
- Consumes: `fonteDados.{obterCanalWhatsapp, listarContas}`, `comAuthOuLogin`,
  `obterSessaoAtual`, `ConectarWhatsapp` (Task 3), `AppShell` com `ativo="configuracoes"`
  (Task 4).

> **Nota de teste:** a página é um Server Component assíncrono de composição fina — toda a
> lógica testável já está coberta nas Tasks 1–3. Não há teste automatizado próprio; a
> verificação da página é feita pelo `npm run build` (Step 4) e pela navegação manual
> (Step 5). Não introduzir um teste de RSC aqui.

- [ ] **Step 1: Criar a página**

Create `frontend/src/app/configuracoes/page.tsx`:

```tsx
import { ConectarWhatsapp } from "@/components/whatsapp/conectar-whatsapp";
import { AppShell } from "@/components/layout/app-shell";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";

export default async function ConfiguracoesPage() {
  const sessao = await obterSessaoAtual();
  const [statusInicial, contas] = await comAuthOuLogin(() =>
    Promise.all([
      fonteDados.obterCanalWhatsapp(sessao?.access_token),
      fonteDados.listarContas(sessao?.access_token),
    ]),
  );
  const numeroBot = process.env.NEXT_PUBLIC_WHATSAPP_NUMERO || undefined;

  return (
    <AppShell ativo="configuracoes">
      <div className="space-y-6">
        <section>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Sistema
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Configurações
          </h1>
        </section>

        <div className="max-w-2xl">
          <ConectarWhatsapp
            statusInicial={statusInicial}
            contas={contas}
            numeroBot={numeroBot}
          />
        </div>
      </div>
    </AppShell>
  );
}
```

- [ ] **Step 2: Criar o loading**

Create `frontend/src/app/configuracoes/loading.tsx`:

```tsx
import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function ConfiguracoesLoading() {
  return (
    <AppShell ativo="configuracoes">
      <EstadoTela
        variante="loading"
        titulo="Carregando configurações"
        descricao="Buscando o status do canal de WhatsApp e suas contas."
      />
    </AppShell>
  );
}
```

- [ ] **Step 3: Criar o error boundary**

Create `frontend/src/app/configuracoes/error.tsx`:

```tsx
"use client";

import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function ConfiguracoesError({ reset }: { reset: () => void }) {
  return (
    <AppShell ativo="configuracoes">
      <EstadoTela
        variante="erro"
        titulo="Não foi possível carregar as configurações"
        descricao="Tente novamente. Se o problema continuar, confira se a fonte de dados do frontend está disponível."
        acao={{ label: "Tentar novamente", onClick: reset }}
      />
    </AppShell>
  );
}
```

- [ ] **Step 4: Verificar tipos, lint e build**

Run: `npm run lint`
Expected: sem erros.

Run: `npm run build`
Expected: build conclui; a rota `/configuracoes` aparece na saída do Next.

- [ ] **Step 5: Rodar a suíte inteira + smoke manual**

Run: `npm test`
Expected: PASS (suíte inteira).

Smoke manual (modo demo, sem backend): `npm run dev`, abrir `/configuracoes` — a tela
abre no estado **conectado** (vínculo de exemplo, telefone mascarado + "Conta corrente");
o item "Configuracoes" aparece no menu lateral.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/app/configuracoes/page.tsx frontend/src/app/configuracoes/loading.tsx frontend/src/app/configuracoes/error.tsx
git commit -m "feat: pagina de configuracoes com conectar whatsapp"
```

---

## Verificação final da fatia

- `npm test` verde (suíte inteira).
- `npm run lint` e `npm run build` sem erros.
- Modo demo: `/configuracoes` abre conectado (vínculo de exemplo); item no menu.
- Modo api (backend rodando): ciclo gerar código → polling → conectado → desparear.

## Ordem e dependências

```
Task 1 (dados) → Task 2 (actions) → Task 3 (componente) → Task 4 (navegação) → Task 5 (página)
```

Task 4 vem antes da Task 5 porque a página usa `AppShell ativo="configuracoes"`, e o tipo
`RotaAtiva` só passa a aceitar esse valor na Task 4. Entre os commits das Tasks 4 e 5 o
item de menu aponta para uma rota ainda inexistente (404 se clicado) — estado intermediário
inofensivo, resolvido ao concluir a Task 5.
