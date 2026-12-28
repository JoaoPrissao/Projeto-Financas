import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Categoria } from "@/types/financeiro";
import { FormularioOrcamento } from "./formulario-orcamento";

const { criarOrcamentoAction } = vi.hoisted(() => ({
  criarOrcamentoAction: vi.fn(),
}));

vi.mock("@/app/orcamentos/actions", () => ({ criarOrcamentoAction }));

const categorias: Categoria[] = [
  {
    id: "c1",
    nome: "Alimentação",
    tipo: "despesa",
    cor: null,
    icone: null,
    global: true,
  },
  {
    id: "c2",
    nome: "Transporte",
    tipo: "despesa",
    cor: null,
    icone: null,
    global: true,
  },
];

describe("FormularioOrcamento", () => {
  beforeEach(() => {
    criarOrcamentoAction.mockReset();
  });

  it("renderiza categorias pelo nome e limite obrigatorio", () => {
    render(<FormularioOrcamento categorias={categorias} />);

    const categoria = screen.getByLabelText("Categoria");
    expect(categoria).toHaveAttribute("name", "categoria");
    expect(categoria).toBeRequired();
    const opcoes = screen.getAllByRole("option") as HTMLOptionElement[];
    expect(opcoes.map((o) => o.value)).toEqual(["Alimentação", "Transporte"]);

    const limite = screen.getByLabelText("Limite mensal");
    expect(limite).toHaveAttribute("name", "limite");
    expect(limite).toBeRequired();
    expect(limite).toHaveAttribute("min", "0");
    expect(limite).toHaveAttribute("step", "0.01");

    expect(
      screen.getByRole("button", { name: "Criar orçamento" }),
    ).toBeInTheDocument();
  });

  it("envia categoria e limite para a action", async () => {
    criarOrcamentoAction.mockResolvedValue({});
    const user = userEvent.setup();
    render(<FormularioOrcamento categorias={categorias} />);

    await user.selectOptions(screen.getByLabelText("Categoria"), "Transporte");
    await user.type(screen.getByLabelText("Limite mensal"), "150.5");
    await user.click(screen.getByRole("button", { name: "Criar orçamento" }));

    await vi.waitFor(() => expect(criarOrcamentoAction).toHaveBeenCalledTimes(1));
    const formData = criarOrcamentoAction.mock.calls[0][1] as FormData;
    expect(formData.get("categoria")).toBe("Transporte");
    expect(formData.get("limite")).toBe("150.5");
  });

  it("mostra o erro devolvido pela action", async () => {
    criarOrcamentoAction.mockResolvedValue({
      erro: "Já existe orçamento para esta categoria.",
    });
    const user = userEvent.setup();
    render(<FormularioOrcamento categorias={categorias} />);

    await user.type(screen.getByLabelText("Limite mensal"), "100");
    await user.click(screen.getByRole("button", { name: "Criar orçamento" }));

    const alerta = await screen.findByRole("alert");
    expect(alerta).toHaveTextContent("Já existe orçamento para esta categoria.");
  });
});
