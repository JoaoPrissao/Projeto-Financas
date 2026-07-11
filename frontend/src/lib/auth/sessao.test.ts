import { cookies } from "next/headers";
import { describe, expect, it, vi } from "vitest";
import { NOME_COOKIE_SESSAO, obterSessaoAtual } from "./sessao";

vi.mock("next/headers", () => ({
  cookies: vi.fn(),
}));

describe("obterSessaoAtual", () => {
  it("retorna null quando nao ha cookie de sessao", async () => {
    vi.mocked(cookies).mockResolvedValue({
      get: () => undefined,
    } as never);

    expect(await obterSessaoAtual()).toBeNull();
  });

  it("retorna o conteudo parseado quando o cookie existe", async () => {
    vi.mocked(cookies).mockResolvedValue({
      get: (nome: string) =>
        nome === NOME_COOKIE_SESSAO
          ? { value: JSON.stringify({ access_token: "a", refresh_token: "r" }) }
          : undefined,
    } as never);

    expect(await obterSessaoAtual()).toEqual({
      access_token: "a",
      refresh_token: "r",
    });
  });

  it("retorna null quando o cookie nao e um JSON valido", async () => {
    vi.mocked(cookies).mockResolvedValue({
      get: () => ({ value: "nao-e-json" }),
    } as never);

    expect(await obterSessaoAtual()).toBeNull();
  });
});
