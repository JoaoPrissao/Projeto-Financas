import { render, screen } from "@testing-library/react";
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
      "cat-alimentacao",
    );
    expect(screen.getByLabelText("Conta")).toHaveDisplayValue(
      "Selecione uma conta",
    );
    expect(screen.getByRole("option", { name: "Conta corrente" })).toHaveValue(
      "conta-corrente",
    );
  });
});
