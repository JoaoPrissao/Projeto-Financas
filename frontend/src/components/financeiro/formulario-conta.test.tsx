import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { FormularioConta } from "./formulario-conta";

describe("FormularioConta", () => {
  it("renderiza campos basicos nomeados para criar conta comum", () => {
    render(<FormularioConta />);

    expect(screen.getByLabelText("Nome")).toHaveAttribute("name", "nome");
    expect(screen.getByLabelText("Tipo")).toHaveAttribute("name", "tipo");
    expect(screen.getByLabelText("Saldo inicial")).toHaveAttribute(
      "name",
      "saldo_inicial",
    );
    expect(screen.queryByLabelText("Limite")).toBeNull();
    expect(screen.queryByLabelText("Dia de fechamento")).toBeNull();
    expect(screen.queryByLabelText("Dia de vencimento")).toBeNull();
  });

  it("revela campos obrigatorios de cartao de credito", async () => {
    const user = userEvent.setup();
    render(<FormularioConta />);

    await user.selectOptions(screen.getByLabelText("Tipo"), "cartao_credito");

    expect(screen.getByLabelText("Limite")).toBeRequired();
    expect(screen.getByLabelText("Dia de fechamento")).toBeRequired();
    expect(screen.getByLabelText("Dia de vencimento")).toBeRequired();
  });
});
