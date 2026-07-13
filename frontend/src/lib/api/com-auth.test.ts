import { redirect } from "next/navigation";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroApi } from "@/lib/fontes-dados/api";
import { comAuthOuLogin } from "./com-auth";

vi.mock("next/navigation", () => ({
  redirect: vi.fn((destino: string) => {
    throw new Error(`NEXT_REDIRECT:${destino}`);
  }),
}));

describe("comAuthOuLogin", () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it("repassa o resultado quando fn resolve", async () => {
    const resultado = await comAuthOuLogin(async () => 42);
    expect(resultado).toBe(42);
    expect(redirect).not.toHaveBeenCalled();
  });

  it("redireciona para o logout quando fn lanca ErroApi 401", async () => {
    await expect(
      comAuthOuLogin(async () => {
        throw new ErroApi(401, "nao autorizado");
      }),
    ).rejects.toThrow("NEXT_REDIRECT:/api/auth/logout");
    expect(redirect).toHaveBeenCalledWith("/api/auth/logout");
  });

  it("redireciona para o logout quando fn lanca ErroApi 403", async () => {
    await expect(
      comAuthOuLogin(async () => {
        throw new ErroApi(403, "proibido");
      }),
    ).rejects.toThrow("NEXT_REDIRECT:/api/auth/logout");
    expect(redirect).toHaveBeenCalledWith("/api/auth/logout");
  });

  it("re-lanca ErroApi 500 sem redirecionar", async () => {
    await expect(
      comAuthOuLogin(async () => {
        throw new ErroApi(500, "erro do servidor");
      }),
    ).rejects.toBeInstanceOf(ErroApi);
    expect(redirect).not.toHaveBeenCalled();
  });

  it("re-lanca erro generico sem redirecionar", async () => {
    await expect(
      comAuthOuLogin(async () => {
        throw new Error("falha de rede");
      }),
    ).rejects.toThrow("falha de rede");
    expect(redirect).not.toHaveBeenCalled();
  });
});
