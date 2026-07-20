// @vitest-environment node

import { NextRequest } from "next/server";
import { SignJWT } from "jose";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { config, middleware } from "./middleware";
import { NOME_COOKIE_SESSAO } from "@/lib/auth/sessao";

function requisicao(caminho: string, comSessao: boolean) {
  const req = new NextRequest(new URL(`http://localhost${caminho}`));
  if (comSessao) {
    req.cookies.set(NOME_COOKIE_SESSAO, JSON.stringify({ access_token: "x" }));
  }
  return req;
}

describe("middleware de route-guard", () => {
  it("inclui /contas no matcher de rotas protegidas", () => {
    expect(config.matcher).toContain("/contas/:path*");
  });

  it("inclui /configuracoes no matcher de rotas protegidas", () => {
    expect(config.matcher).toContain("/configuracoes/:path*");
  });

  it("redireciona /configuracoes sem sessao para /login", async () => {
    const res = await middleware(requisicao("/configuracoes", false));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/login");
  });

  it("redireciona rota protegida sem sessao para /login", async () => {
    const res = await middleware(requisicao("/dashboard", false));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/login");
  });

  it("deixa passar rota protegida com sessao", async () => {
    const res = await middleware(requisicao("/dashboard", true));
    expect(res.headers.get("location")).toBeNull();
  });

  it("redireciona /login com sessao para /dashboard", async () => {
    const res = await middleware(requisicao("/login", true));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/dashboard");
  });

  it("deixa passar /login sem sessao", async () => {
    const res = await middleware(requisicao("/login", false));
    expect(res.headers.get("location")).toBeNull();
  });
});

const SEGREDO = "segredo-de-teste-do-middleware";

async function tokenAssinado(
  tipo: "access" | "refresh",
  expiraEmSegundos: number,
  segredo = SEGREDO,
) {
  const agora = Math.floor(Date.now() / 1000);
  return new SignJWT({ sub: "u1", tenant_id: "t1", type: tipo })
    .setProtectedHeader({ alg: "HS256" })
    .setIssuedAt(agora)
    .setExpirationTime(agora + expiraEmSegundos)
    .sign(new TextEncoder().encode(segredo));
}

function requisicaoComCookie(caminho: string, cookieValor: string | null) {
  const req = new NextRequest(new URL(`http://localhost${caminho}`));
  if (cookieValor !== null) {
    req.cookies.set(NOME_COOKIE_SESSAO, cookieValor);
  }
  return req;
}

describe("middleware em modo api", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");
    vi.stubEnv("AUTH_SECRET_KEY", SEGREDO);
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("deixa passar quando o access token e valido", async () => {
    const access = await tokenAssinado("access", 3600);
    const refresh = await tokenAssinado("refresh", 7 * 24 * 3600);
    const fetchSpy = vi.spyOn(global, "fetch");

    const res = await middleware(
      requisicaoComCookie(
        "/dashboard",
        JSON.stringify({ access_token: access, refresh_token: refresh }),
      ),
    );

    expect(res.headers.get("location")).toBeNull();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("renova quando o access token esta expirado e o refresh e valido", async () => {
    const access = await tokenAssinado("access", -10);
    const refresh = await tokenAssinado("refresh", 7 * 24 * 3600);
    vi.spyOn(global, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/auth/refresh")) {
        return new Response(
          JSON.stringify({
            access_token: "novo-access",
            refresh_token: "novo-refresh",
            token_type: "bearer",
          }),
          { status: 200 },
        );
      }
      throw new Error(`chamada inesperada: ${url}`);
    });

    const res = await middleware(
      requisicaoComCookie(
        "/dashboard",
        JSON.stringify({ access_token: access, refresh_token: refresh }),
      ),
    );

    expect(res.headers.get("location")).toBeNull();
    const setCookie = res.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("novo-access");
  });

  it("na renovacao, propaga o cookie novo para a request downstream", async () => {
    const access = await tokenAssinado("access", -10);
    const refresh = await tokenAssinado("refresh", 7 * 24 * 3600);
    vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: "novo-access",
          refresh_token: "novo-refresh",
          token_type: "bearer",
        }),
        { status: 200 },
      ),
    );

    const req = requisicaoComCookie(
      "/dashboard",
      JSON.stringify({ access_token: access, refresh_token: refresh }),
    );
    const res = await middleware(req);

    // Set-Cookie para o browser (comportamento ja existente)
    expect(res.headers.get("set-cookie") ?? "").toContain("novo-access");
    // Request mutada: o Server Component downstream lera o token novo
    expect(req.cookies.get(NOME_COOKIE_SESSAO)?.value ?? "").toContain(
      "novo-access",
    );
  });

  it("redireciona para /login e limpa o cookie quando o refresh tambem e invalido", async () => {
    const access = await tokenAssinado("access", -10);
    const refresh = await tokenAssinado("refresh", -10);
    const fetchSpy = vi.spyOn(global, "fetch");

    const res = await middleware(
      requisicaoComCookie(
        "/dashboard",
        JSON.stringify({ access_token: access, refresh_token: refresh }),
      ),
    );

    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/login");
    expect(res.headers.get("set-cookie")).toContain("Max-Age=0");
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("redireciona para /login quando a chamada de refresh falha", async () => {
    const access = await tokenAssinado("access", -10);
    const refresh = await tokenAssinado("refresh", 7 * 24 * 3600);
    vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ erro: "fora do ar" }), { status: 500 }),
    );

    const res = await middleware(
      requisicaoComCookie(
        "/dashboard",
        JSON.stringify({ access_token: access, refresh_token: refresh }),
      ),
    );

    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/login");
    expect(res.headers.get("set-cookie")).toContain("Max-Age=0");
  });

  it("rejeita um access token com assinatura forjada e recorre ao refresh", async () => {
    const accessForjado = await tokenAssinado("access", 3600, "segredo-errado");
    const refresh = await tokenAssinado("refresh", 7 * 24 * 3600);
    vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: "novo-access",
          refresh_token: "novo-refresh",
          token_type: "bearer",
        }),
        { status: 200 },
      ),
    );

    const res = await middleware(
      requisicaoComCookie(
        "/dashboard",
        JSON.stringify({ access_token: accessForjado, refresh_token: refresh }),
      ),
    );

    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("set-cookie")).toContain("novo-access");
  });

  it("redireciona /login com sessao valida para /dashboard", async () => {
    const access = await tokenAssinado("access", 3600);
    const refresh = await tokenAssinado("refresh", 7 * 24 * 3600);

    const res = await middleware(
      requisicaoComCookie(
        "/login",
        JSON.stringify({ access_token: access, refresh_token: refresh }),
      ),
    );

    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/dashboard");
  });

  it("sem cookie nenhum, redireciona rota protegida para /login sem chamar fetch", async () => {
    const fetchSpy = vi.spyOn(global, "fetch");

    const res = await middleware(requisicaoComCookie("/dashboard", null));

    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/login");
    expect(fetchSpy).not.toHaveBeenCalled();
  });
});
