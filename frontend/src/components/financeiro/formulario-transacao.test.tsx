import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { categoriasMock, contasMock } from "@/lib/dados-mock";
import { FormularioTransacao } from "./formulario-transacao";

describe("FormularioTransacao", () => {
  it("renderiza categorias e contas vindas do contrato", () => {
    render(
      <FormularioTransacao categorias={categoriasMock} contas={contasMock} />,
    );

    expect(screen.getByLabelText("Categoria")).toHaveDisplayValue(
      "Selecione uma categoria",
    );
    expect(screen.getByRole("option", { name: "Alimentacao" })).toHaveValue(
      "Alimentacao",
    );
    expect(screen.getByLabelText("Conta")).toHaveDisplayValue(
      "Selecione uma conta",
    );
    expect(screen.getByRole("option", { name: "Conta corrente" })).toHaveValue(
      "Conta corrente",
    );
  });

  it("remove transferencia do tipo de transacao e envia campos nomeados", () => {
    render(
      <FormularioTransacao categorias={categoriasMock} contas={contasMock} />,
    );

    expect(screen.queryByRole("option", { name: "Transferencia" })).toBeNull();
    expect(screen.getByLabelText("Tipo")).toHaveAttribute("name", "tipo");
    expect(screen.getByLabelText("Descricao")).toHaveAttribute(
      "name",
      "descricao",
    );
    expect(screen.getByLabelText("Valor")).toHaveAttribute("name", "valor");
    expect(screen.getByLabelText("Data")).toHaveAttribute("name", "data");
    expect(screen.getByLabelText("Categoria")).toHaveAttribute(
      "name",
      "categoria",
    );
    expect(screen.getByLabelText("Conta")).toHaveAttribute("name", "conta");
  });

  it("filtra categorias pelo tipo selecionado", async () => {
    const user = userEvent.setup();
    render(
      <FormularioTransacao categorias={categoriasMock} contas={contasMock} />,
    );

    expect(screen.getByRole("option", { name: "Alimentacao" })).toBeVisible();

    await user.selectOptions(screen.getByLabelText("Tipo"), "receita");

    expect(screen.getByRole("option", { name: "Renda" })).toBeVisible();
    expect(screen.queryByRole("option", { name: "Alimentacao" })).toBeNull();
  });
});
