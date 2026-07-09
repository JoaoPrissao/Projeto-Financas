import { render, screen } from "@testing-library/react";
import { createElement } from "react";
import { describe, expect, it } from "vitest";
import { CartaoKpi } from "./cartao-kpi";

describe("CartaoKpi", () => {
  it("renderiza titulo, valor e descricao", () => {
    render(createElement(CartaoKpi, {
      titulo: "Resultado do mes",
      valor: "R$ 4.350,00",
      descricao: "Receitas menos despesas",
      tom: "positivo",
    }));

    expect(screen.getByText("Resultado do mes")).toBeInTheDocument();
    expect(screen.getByText("R$ 4.350,00")).toBeInTheDocument();
    expect(screen.getByText("Receitas menos despesas")).toBeInTheDocument();
  });
});
