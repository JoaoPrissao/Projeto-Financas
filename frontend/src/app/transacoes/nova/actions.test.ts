import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { criarTransacaoAction } from "./actions";

vi.mock("next/cache", () => ({
  revalidatePath: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  redirect: vi.fn((destino: string) => {
    throw new Error(`NEXT_REDIRECT:${destino}`);
  }),
}));

vi.mock("@/lib/auth/sessao", () => ({
  obterSessaoAtual: vi.fn(),
}));

vi.mock("@/lib/fontes-dados", () => ({
  fonteDados: {
    criarTransacao: vi.fn(),
  },
}));

function formTransacao(categoria = "Alimentacao") {
  const formData = new FormData();
  formData.set("tipo", "despesa");
  formData.set("descricao", "Mercado");
  formData.set("valor", "130.45");
  formData.set("data", "2026-07-13");
  formData.set("conta", "Conta corrente");
  formData.set("categoria", categoria);
  return formData;
}

describe("criarTransacaoAction", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(obterSessaoAtual).mockResolvedValue({
      access_token: "token-api",
      refresh_token: "refresh-api",
    });
    vi.mocked(fonteDados.criarTransacao).mockResolvedValue({
      id: "t1",
      tipo: "despesa",
      descricao: "Mercado",
      valor: 130.45,
      categoria: "Alimentacao",
      conta: "Conta corrente",
      data: "2026-07-13",
    });
  });

  it("cria transacao com token da sessao, revalida telas e redireciona para historico", async () => {
    await expect(criarTransacaoAction({}, formTransacao())).rejects.toThrow(
      "NEXT_REDIRECT:/transacoes",
    );

    expect(fonteDados.criarTransacao).toHaveBeenCalledWith(
      {
        tipo: "despesa",
        descricao: "Mercado",
        valor: 130.45,
        data: "2026-07-13",
        conta: "Conta corrente",
        categoria: "Alimentacao",
      },
      "token-api",
    );
    expect(revalidatePath).toHaveBeenCalledWith("/dashboard");
    expect(revalidatePath).toHaveBeenCalledWith("/transacoes");
    expect(redirect).toHaveBeenCalledWith("/transacoes");
  });

  it("omite categoria vazia do payload", async () => {
    await expect(criarTransacaoAction({}, formTransacao(""))).rejects.toThrow(
      "NEXT_REDIRECT:/transacoes",
    );

    expect(fonteDados.criarTransacao).toHaveBeenCalledWith(
      {
        tipo: "despesa",
        descricao: "Mercado",
        valor: 130.45,
        data: "2026-07-13",
        conta: "Conta corrente",
      },
      "token-api",
    );
  });

  it("retorna erro de API para o estado do formulario", async () => {
    vi.mocked(fonteDados.criarTransacao).mockRejectedValue(
      new ErroApi(422, "Conta obrigatoria"),
    );

    await expect(criarTransacaoAction({}, formTransacao())).resolves.toEqual({
      erro: "Conta obrigatoria",
    });
    expect(redirect).not.toHaveBeenCalled();
  });

  it("redireciona para login quando a API recusa a sessao", async () => {
    vi.mocked(fonteDados.criarTransacao).mockRejectedValue(
      new ErroApi(401, "nao autorizado"),
    );

    await expect(criarTransacaoAction({}, formTransacao())).rejects.toThrow(
      "NEXT_REDIRECT:/login",
    );
    expect(redirect).toHaveBeenCalledWith("/login");
  });
});
