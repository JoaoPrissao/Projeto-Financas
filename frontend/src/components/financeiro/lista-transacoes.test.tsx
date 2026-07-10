import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ListaTransacoes } from "./lista-transacoes";

describe("ListaTransacoes", () => {
  it("renderiza estado vazio quando nao ha transacoes", () => {
    render(
      <ListaTransacoes
        transacoes={[]}
        vazio={{
          titulo: "Nenhum resultado",
          descricao: "Ajuste os filtros para ampliar a busca.",
        }}
      />,
    );

    expect(screen.getByText("Nenhum resultado")).toBeInTheDocument();
    expect(
      screen.getByText("Ajuste os filtros para ampliar a busca."),
    ).toBeInTheDocument();
  });
});
