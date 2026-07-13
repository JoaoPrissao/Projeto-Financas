import { describe, expect, it } from "vitest";
import { GET, POST } from "./route";

describe("POST /api/auth/logout", () => {
  it("expira o cookie de sessao", async () => {
    const resposta = await POST();

    expect(resposta.status).toBe(200);
    await expect(resposta.json()).resolves.toEqual({ ok: true });
    const setCookie = resposta.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("financas.sessao=");
    expect(setCookie).toContain("Max-Age=0");
  });
});

describe("GET /api/auth/logout", () => {
  it("expira o cookie de sessao e redireciona para login expirado", async () => {
    const resposta = await GET(new Request("https://financas.test/api/auth/logout"));

    expect(resposta.status).toBe(307);
    expect(resposta.headers.get("location")).toBe(
      "https://financas.test/login?sessao=expirada",
    );
    const setCookie = resposta.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("financas.sessao=");
    expect(setCookie).toContain("Max-Age=0");
  });
});
