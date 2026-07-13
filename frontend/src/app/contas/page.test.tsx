import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";
import ContasPage from "./page";

vi.mock("@/components/financeiro/formulario-conta", () => ({
  FormularioConta: () => <form aria-label="Nova conta" />,
}));

vi.mock("@/lib/api/com-auth", () => ({
  comAuthOuLogin: vi.fn((fn: () => Promise<unknown>) => fn()),
}));

vi.mock("@/lib/auth/sessao", () => ({
  obterSessaoAtual: vi.fn(),
}));

vi.mock("@/lib/fontes-dados", () => ({
  fonteDados: {
    listarContas: vi.fn(),
  },
}));

describe("ContasPage", () => {
  it("lista contas autenticadas e renderiza formulario de criacao", async () => {
    vi.mocked(obterSessaoAtual).mockResolvedValue({
      access_token: "token-api",
      refresh_token: "refresh-api",
    });
    vi.mocked(fonteDados.listarContas).mockResolvedValue([
      {
        id: "conta-1",
        nome: "Conta Corrente",
        tipo: "corrente",
        saldo: 1000,
        limite: null,
        dia_fechamento: null,
        dia_vencimento: null,
        ativo: true,
      },
    ]);

    render(await ContasPage());

    expect(comAuthOuLogin).toHaveBeenCalled();
    expect(fonteDados.listarContas).toHaveBeenCalledWith("token-api");
    expect(screen.getByRole("heading", { name: "Contas" })).toBeVisible();
    expect(screen.getByText("Conta Corrente")).toBeVisible();
    expect(screen.getByRole("form", { name: "Nova conta" })).toBeVisible();
  });
});
