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
