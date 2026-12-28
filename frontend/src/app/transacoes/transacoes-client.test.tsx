import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Transacao } from "@/types/financeiro";
import { TransacoesClient } from "./transacoes-client";

const transacoes: Transacao[] = [
  {
    id: "t1",
    tipo: "despesa",
    descricao: "Mercado",
    valor: 120,
    categoria: "Alimentação",
    conta: "Corrente",
    data: "2026-07-10",
  },
  {
    id: "t2",
    tipo: "receita",
    descricao: "Salário",
    valor: 5000,
    categoria: null,
    conta: "Corrente",
    data: "2026-07-05",
  },
  {
    id: "t3",
    tipo: "despesa",
    descricao: "Uber",
    valor: 30,
    categoria: "Transporte",
    conta: "Corrente",
    data: "2026-07-08",
  },
];

describe("TransacoesClient", () => {
  it("mostra todas sem filtro", () => {
    render(<TransacoesClient transacoes={transacoes} />);

    expect(screen.getByText("Mercado")).toBeInTheDocument();
    expect(screen.getByText("Salário")).toBeInTheDocument();
    expect(screen.getByText("Uber")).toBeInTheDocument();
  });

  it("filtra pelo termo sem diferenciar maiusculas", async () => {
    const user = userEvent.setup();
    render(<TransacoesClient transacoes={transacoes} />);

    await user.type(screen.getByPlaceholderText("Buscar por descrição"), "MERC");

    expect(screen.getByText("Mercado")).toBeInTheDocument();
    expect(screen.queryByText("Salário")).toBeNull();
    expect(screen.queryByText("Uber")).toBeNull();
  });

  it("filtra pelo tipo", async () => {
    const user = userEvent.setup();
    render(<TransacoesClient transacoes={transacoes} />);

    await user.selectOptions(screen.getByRole("combobox"), "receita");

    expect(screen.getByText("Salário")).toBeInTheDocument();
    expect(screen.queryByText("Mercado")).toBeNull();
    expect(screen.queryByText("Uber")).toBeNull();
  });

  it("mostra estado vazio proprio quando nada bate", async () => {
    const user = userEvent.setup();
    render(<TransacoesClient transacoes={transacoes} />);

    await user.type(
      screen.getByPlaceholderText("Buscar por descrição"),
      "inexistente",
    );

    expect(screen.getByText("Nenhum resultado encontrado")).toBeInTheDocument();
    expect(screen.queryByText("Mercado")).toBeNull();
  });
});
