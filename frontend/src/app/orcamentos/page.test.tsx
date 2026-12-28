import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { obterDadosOrcamentos } from "@/lib/api/financeiro";
import { fonteDados } from "@/lib/fontes-dados";
import OrcamentosPage from "./page";

vi.mock("@/components/financeiro/formulario-orcamento", () => ({
  FormularioOrcamento: () => <form aria-label="Novo orçamento" />,
}));
vi.mock("@/lib/api/com-auth", () => ({
  comAuthOuLogin: vi.fn((fn: () => Promise<unknown>) => fn()),
}));
vi.mock("@/lib/auth/sessao", () => ({ obterSessaoAtual: vi.fn() }));
vi.mock("@/lib/api/financeiro", () => ({ obterDadosOrcamentos: vi.fn() }));
vi.mock("@/lib/fontes-dados", () => ({
  fonteDados: { listarCategorias: vi.fn() },
}));

const categoriasDespesa = [
  {
    id: "cat-moradia",
    nome: "Moradia",
    tipo: "despesa" as const,
    cor: null,
    icone: null,
    global: true,
  },
];

describe("OrcamentosPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(obterSessaoAtual).mockResolvedValue({
      access_token: "token-api",
      refresh_token: "refresh-api",
    });
    vi.mocked(fonteDados.listarCategorias).mockResolvedValue(categoriasDespesa);
  });

  it("lista orcamentos reais com status do backend e o formulario", async () => {
    vi.mocked(obterDadosOrcamentos).mockResolvedValue({
      orcamentos: [
        {
          id: "o1",
          nome: "Moradia",
          categoria: "Moradia",
          limite: 3000,
          usado: 2400,
          disponivel: 600,
          percentual: 80,
          status: "alerta",
        },
      ],
      limiteTotal: 3000,
      usadoTotal: 2400,
      disponivelTotal: 600,
      percentualTotal: 80,
    });

    render(await OrcamentosPage());

    expect(comAuthOuLogin).toHaveBeenCalled();
    expect(screen.getAllByText("Moradia")[0]).toBeVisible();
    expect(screen.getByText("Alerta")).toBeVisible();
    expect(screen.getByRole("form", { name: "Novo orçamento" })).toBeVisible();
  });

  it("exibe empty-state quando nao ha orcamentos", async () => {
    vi.mocked(obterDadosOrcamentos).mockResolvedValue({
      orcamentos: [],
      limiteTotal: 0,
      usadoTotal: 0,
      disponivelTotal: 0,
      percentualTotal: 0,
    });

    render(await OrcamentosPage());

    expect(screen.getByText(/nenhum orçamento/i)).toBeVisible();
    expect(screen.getByRole("form", { name: "Novo orçamento" })).toBeVisible();
  });
});
