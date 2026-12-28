import { beforeEach, describe, expect, it, vi } from "vitest";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";
import { GET, POST } from "./route";

vi.mock("@/lib/auth/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/auth/sessao")>()),
  obterSessaoAtual: vi.fn(),
}));

vi.mock("@/lib/fontes-dados", () => ({
  fonteDados: { logout: vi.fn() },
}));

const sessao = { access_token: "a", refresh_token: "r" };

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(obterSessaoAtual).mockResolvedValue(sessao);
  vi.mocked(fonteDados.logout).mockResolvedValue(undefined);
});

describe("POST /api/auth/logout", () => {
  it("revoga o refresh no backend e expira o cookie de sessao", async () => {
    const resposta = await POST();

    expect(resposta.status).toBe(200);
    await expect(resposta.json()).resolves.toEqual({ ok: true });
    const setCookie = resposta.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("financas.sessao=");
    expect(setCookie).toContain("Max-Age=0");
    expect(fonteDados.logout).toHaveBeenCalledTimes(1);
    expect(fonteDados.logout).toHaveBeenCalledWith("r");
  });

  it("expira o cookie mesmo se o backend falhar", async () => {
    vi.mocked(fonteDados.logout).mockRejectedValue(new Error("backend fora"));

    const resposta = await POST();

    expect(resposta.status).toBe(200);
    await expect(resposta.json()).resolves.toEqual({ ok: true });
    expect(resposta.headers.get("set-cookie") ?? "").toContain("Max-Age=0");
  });

  it("sem sessao nao chama o backend e expira o cookie", async () => {
    vi.mocked(obterSessaoAtual).mockResolvedValue(null);

    const resposta = await POST();

    expect(fonteDados.logout).not.toHaveBeenCalled();
    expect(resposta.headers.get("set-cookie") ?? "").toContain("Max-Age=0");
  });
});

describe("GET /api/auth/logout", () => {
  const url = "https://financas.test/api/auth/logout";

  it("revoga o refresh, expira o cookie e redireciona para login expirado", async () => {
    const resposta = await GET(new Request(url));

    expect(resposta.status).toBe(307);
    expect(resposta.headers.get("location")).toBe(
      "https://financas.test/login?sessao=expirada",
    );
    const setCookie = resposta.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("financas.sessao=");
    expect(setCookie).toContain("Max-Age=0");
    expect(fonteDados.logout).toHaveBeenCalledWith("r");
  });

  it("redireciona e expira o cookie mesmo se o backend falhar", async () => {
    vi.mocked(fonteDados.logout).mockRejectedValue(new Error("backend fora"));

    const resposta = await GET(new Request(url));

    expect(resposta.status).toBe(307);
    expect(resposta.headers.get("set-cookie") ?? "").toContain("Max-Age=0");
  });
});
