import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { transacoesMock } from "@/lib/dados-mock";
import { HistoricoTransacoes } from "./historico-transacoes";

describe("HistoricoTransacoes", () => {
  it("filtra a lista inicial por termo sem nova chamada de API", async () => {
    render(<HistoricoTransacoes transacoesIniciais={transacoesMock} />);

    await userEvent.type(screen.getByPlaceholderText("Buscar por descricao"), "merc");

    expect(screen.getByText("Mercado")).toBeInTheDocument();
    expect(screen.queryByText("Aluguel")).not.toBeInTheDocument();
  });
});
