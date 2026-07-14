import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import { criarOrcamentoAction } from "./actions";

vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: vi.fn((destino: string) => {
    throw new Error(`NEXT_REDIRECT:${destino}`);
  }),
}));
vi.mock("@/lib/auth/sessao", () => ({ obterSessaoAtual: vi.fn() }));
vi.mock("@/lib/fontes-dados", () => ({
  fonteDados: { criarOrcamento: vi.fn() },
}));

function formOrcamento(categoria = "Moradia", limite = "1500") {
  const formData = new FormData();
  formData.set("categoria", categoria);
  formData.set("limite", limite);
  return formData;
}

describe("criarOrcamentoAction", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-13T12:00:00Z"));
    vi.mocked(obterSessaoAtual).mockResolvedValue({
      access_token: "token-api",
      refresh_token: "refresh-api",
    });
    vi.mocked(fonteDados.criarOrcamento).mockResolvedValue({
      id: "orc-1",
      nome: "Moradia",
      categoria: "Moradia",
      limite: 1500,
      usado: 0,
      disponivel: 1500,
      percentual: 0,
      status: "ok",
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("cria orcamento do mes corrente com o token da sessao, revalida e volta a /orcamentos", async () => {
    await expect(criarOrcamentoAction({}, formOrcamento())).rejects.toThrow(
      "NEXT_REDIRECT:/orcamentos",
    );

    expect(fonteDados.criarOrcamento).toHaveBeenCalledWith(
      { categoria: "Moradia", ano: 2026, mes: 7, limite: 1500 },
      "token-api",
    );
    expect(revalidatePath).toHaveBeenCalledWith("/orcamentos");
    expect(redirect).toHaveBeenCalledWith("/orcamentos");
  });

  it("retorna a mensagem do backend quando ha orcamento duplicado (409)", async () => {
    vi.mocked(fonteDados.criarOrcamento).mockRejectedValue(
      new ErroApi(409, "Ja existe um orcamento para essa categoria nesse periodo."),
    );

    await expect(criarOrcamentoAction({}, formOrcamento())).resolves.toEqual({
      erro: "Ja existe um orcamento para essa categoria nesse periodo.",
    });
    expect(redirect).not.toHaveBeenCalled();
  });

  it("redireciona para login quando a API recusa a sessao (401)", async () => {
    vi.mocked(fonteDados.criarOrcamento).mockRejectedValue(
      new ErroApi(401, "nao autorizado"),
    );

    await expect(criarOrcamentoAction({}, formOrcamento())).rejects.toThrow(
      "NEXT_REDIRECT:/login",
    );
    expect(redirect).toHaveBeenCalledWith("/login");
  });
});
