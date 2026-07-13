import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DashboardPage from "./page";

vi.mock("@/lib/api/com-auth", () => ({
  comAuthOuLogin: vi.fn((fn: () => Promise<unknown>) => fn()),
}));

vi.mock("@/lib/api/financeiro", () => ({
  obterDadosDashboard: vi.fn(async () => ({
    resumo: {
      receitas: 5000,
      despesas: 3200,
      resultado: 1800,
      quantidade: 4,
    },
    ultimasTransacoes: [],
    gastosPorMes: [20, 35, 45, 30, 70, 55],
    meses: ["Fev", "Mar", "Abr", "Mai", "Jun", "Jul"],
  })),
}));

describe("DashboardPage", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("usa descricao neutra para lancamentos", async () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(await DashboardPage());

    expect(screen.getByText("Lancamentos no periodo")).toBeVisible();
    expect(screen.queryByText(/Transacoes no mock/i)).not.toBeInTheDocument();
  });

  it("nao exibe o aviso operacional em modo api", async () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(await DashboardPage());

    expect(
      screen.queryByText(/Proximo sinal operacional/i),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/Ambiente demo/i)).not.toBeInTheDocument();
  });

  it("exibe aviso de ambiente demo em modo mock", async () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "mock");

    render(await DashboardPage());

    expect(screen.getByText(/Proximo sinal operacional/i)).toBeVisible();
    expect(screen.getByText("Ambiente demo - dados de exemplo.")).toBeVisible();
  });
});
