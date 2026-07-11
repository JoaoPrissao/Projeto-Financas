import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ListaTransacoes } from "./lista-transacoes";
import type { Transacao } from "@/types/financeiro";

describe("ListaTransacoes", () => {
  it("renderiza categoria nula e transferencia sem sinal negativo", () => {
    const transacoes: Transacao[] = [
      {
        id: "t1",
        tipo: "transferencia",
        descricao: "Reserva de emergencia",
        valor: 350,
        categoria: null,
        conta: "Conta corrente",
        data: "2026-07-09",
      },
    ];

    render(<ListaTransacoes transacoes={transacoes} />);

    expect(screen.getByText(/Sem categoria/)).toBeInTheDocument();
    expect(screen.getByText("R$ 350,00")).toBeInTheDocument();
    expect(screen.queryByText("-R$ 350,00")).not.toBeInTheDocument();
  });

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
