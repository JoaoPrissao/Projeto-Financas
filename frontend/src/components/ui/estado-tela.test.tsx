import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EstadoTela } from "./estado-tela";

describe("EstadoTela", () => {
  it("renderiza titulo, descricao e acao", () => {
    render(
      <EstadoTela
        titulo="Sem transacoes"
        descricao="Quando houver lancamentos, eles aparecem aqui."
        acao={{ href: "/transacoes/nova", label: "Nova transacao" }}
      />,
    );

    expect(screen.getByText("Sem transacoes")).toBeInTheDocument();
    expect(
      screen.getByText("Quando houver lancamentos, eles aparecem aqui."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nova transacao" })).toHaveAttribute(
      "href",
      "/transacoes/nova",
    );
  });

  it("marca a variante loading como status acessivel", () => {
    render(
      <EstadoTela
        titulo="Carregando dashboard"
        descricao="Buscando seus indicadores financeiros."
        variante="loading"
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("Carregando dashboard");
  });
});
