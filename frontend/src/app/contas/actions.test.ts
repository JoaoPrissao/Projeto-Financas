import { redirect } from "next/navigation";
import { revalidatePath } from "next/cache";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import { criarContaAction } from "./actions";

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
    criarConta: vi.fn(),
  },
}));

function formConta(tipo = "corrente") {
  const formData = new FormData();
  formData.set("nome", tipo === "cartao_credito" ? "Cartao viagem" : "Reserva");
  formData.set("tipo", tipo);
  formData.set("saldo_inicial", tipo === "cartao_credito" ? "0" : "800");
  if (tipo === "cartao_credito") {
    formData.set("limite", "3000");
    formData.set("dia_fechamento", "8");
    formData.set("dia_vencimento", "15");
  }
  return formData;
}

describe("criarContaAction", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(obterSessaoAtual).mockResolvedValue({
      access_token: "token-api",
      refresh_token: "refresh-api",
    });
    vi.mocked(fonteDados.criarConta).mockResolvedValue({
      id: "conta-1",
      nome: "Reserva",
      tipo: "corrente",
      saldo: 800,
      limite: null,
      dia_fechamento: null,
      dia_vencimento: null,
      ativo: true,
    });
  });

  it("cria conta comum com token da sessao, revalida e permanece em /contas", async () => {
    await expect(criarContaAction({}, formConta())).rejects.toThrow(
      "NEXT_REDIRECT:/contas",
    );

    expect(fonteDados.criarConta).toHaveBeenCalledWith(
      {
        nome: "Reserva",
        tipo: "corrente",
        saldo_inicial: 800,
      },
      "token-api",
    );
    expect(revalidatePath).toHaveBeenCalledWith("/contas");
    expect(redirect).toHaveBeenCalledWith("/contas");
  });

  it("inclui campos obrigatorios quando o tipo e cartao de credito", async () => {
    await expect(
      criarContaAction({}, formConta("cartao_credito")),
    ).rejects.toThrow("NEXT_REDIRECT:/contas");

    expect(fonteDados.criarConta).toHaveBeenCalledWith(
      {
        nome: "Cartao viagem",
        tipo: "cartao_credito",
        saldo_inicial: 0,
        limite: 3000,
        dia_fechamento: 8,
        dia_vencimento: 15,
      },
      "token-api",
    );
  });

  it("retorna erro de API para o estado do formulario", async () => {
    vi.mocked(fonteDados.criarConta).mockRejectedValue(
      new ErroApi(422, "Limite obrigatorio"),
    );

    await expect(criarContaAction({}, formConta("cartao_credito"))).resolves.toEqual({
      erro: "Limite obrigatorio",
    });
    expect(redirect).not.toHaveBeenCalled();
  });

  it("redireciona para login quando a API recusa a sessao", async () => {
    vi.mocked(fonteDados.criarConta).mockRejectedValue(
      new ErroApi(403, "proibido"),
    );

    await expect(criarContaAction({}, formConta())).rejects.toThrow(
      "NEXT_REDIRECT:/login",
    );
    expect(redirect).toHaveBeenCalledWith("/login");
  });
});
