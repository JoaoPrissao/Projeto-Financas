import { render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { obterDadosRelatorios } from "@/lib/api/financeiro";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import RelatoriosPage from "./page";

vi.mock("@/lib/api/com-auth", () => ({
  comAuthOuLogin: vi.fn((fn: () => Promise<unknown>) => fn()),
}));
vi.mock("@/lib/auth/sessao", () => ({ obterSessaoAtual: vi.fn() }));
vi.mock("@/lib/api/financeiro", () => ({ obterDadosRelatorios: vi.fn() }));

const dados = {
  evolucaoMensal: [
    { ano: 2026, mes: 6, receitas: 5200, despesas: 3020 },
    { ano: 2026, mes: 7, receitas: 5200, despesas: 2634.55 },
  ],
  gastosPorCategoria: [
    { categoria: "Moradia", valor: 1650, percentual: 62.6, cor: "#E4A93F" },
  ],
  insightsFinanceiros: [
    {
      titulo: "Resultado positivo",
      descricao: "Sobra de caixa.",
      tom: "positivo" as const,
    },
  ],
  totalDespesas: 2634.55,
  resultadoAtual: 2565.45,
  maiorValorMensal: 5200,
};

describe("RelatoriosPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(obterSessaoAtual).mockResolvedValue({
      access_token: "token-api",
      refresh_token: "refresh-api",
    });
    vi.mocked(obterDadosRelatorios).mockResolvedValue(dados);
  });

  it("passa a granularidade da URL para obterDadosRelatorios", async () => {
    render(
      await RelatoriosPage({
        searchParams: Promise.resolve({ granularidade: "trimestre" }),
      }),
    );

    expect(obterDadosRelatorios).toHaveBeenCalledWith(
      expect.objectContaining({ granularidade: "trimestre" }),
    );
  });

  it("default mes e mostra o seletor + evolucao, sem widget de orcamentos", async () => {
    render(await RelatoriosPage({ searchParams: Promise.resolve({}) }));

    expect(obterDadosRelatorios).toHaveBeenCalledWith(
      expect.objectContaining({ granularidade: "mes" }),
    );
    expect(screen.getByRole("link", { name: "Trimestre" })).toBeVisible();
    expect(screen.getByText("jul")).toBeVisible();
    expect(screen.queryByText(/orcamentos demo/i)).not.toBeInTheDocument();
  });

  it("renderiza os insights reais sem selo demo no bloco", async () => {
    render(await RelatoriosPage({ searchParams: Promise.resolve({}) }));

    const blocoLeituras = screen.getByText("Leituras do mês").closest("article");
    expect(blocoLeituras).not.toBeNull();
    expect(within(blocoLeituras!).queryByText("demo")).not.toBeInTheDocument();
    expect(screen.getByText("Resultado positivo")).toBeVisible();
    expect(screen.queryByText(/mock/i)).not.toBeInTheDocument();
  });

  it("mostra empty-state quando nao ha insights", async () => {
    vi.mocked(obterDadosRelatorios).mockResolvedValue({
      ...dados,
      insightsFinanceiros: [],
    });

    render(await RelatoriosPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getByText(/sem leituras para o mês/i)).toBeVisible();
  });

  it("usa textos acentuados nos títulos e no seletor de período", async () => {
    render(await RelatoriosPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getAllByText("Relatórios").length).toBeGreaterThan(0);
    expect(screen.getByText("Evolução mensal")).toBeVisible();
    expect(screen.getByRole("link", { name: "Mês" })).toBeVisible();
  });

  it("deixa os quadros e o gráfico encolherem no celular sem vazar a página", async () => {
    render(await RelatoriosPage({ searchParams: Promise.resolve({}) }));

    expect(screen.getByTestId("quadro-evolucao")).toHaveClass(
      "min-w-0",
      "overflow-hidden",
    );
    expect(screen.getByTestId("quadro-categorias")).toHaveClass("min-w-0");
    expect(screen.getByTestId("grafico-evolucao")).toHaveClass("min-w-0", "gap-1");
  });
});
