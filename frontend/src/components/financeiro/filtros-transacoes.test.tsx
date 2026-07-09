import { describe, expect, it } from "vitest";
import { filtrarTransacoes } from "./filtros-transacoes";
import type { Transacao } from "@/types/financeiro";

const transacoes: Transacao[] = [
  {
    id: "t1",
    tipo: "receita",
    descricao: "Salario",
    valor: 5000,
    categoria: "Renda",
    conta: "Conta corrente",
    data: "2026-07-05",
  },
  {
    id: "t2",
    tipo: "despesa",
    descricao: "Mercado",
    valor: 500,
    categoria: "Alimentacao",
    conta: "Cartao",
    data: "2026-07-06",
  },
];

describe("filtrarTransacoes", () => {
  it("filtra por termo na descricao", () => {
    const resultado = filtrarTransacoes(transacoes, {
      termo: "merc",
      tipo: "todos",
    });

    expect(resultado).toHaveLength(1);
    expect(resultado[0]?.descricao).toBe("Mercado");
  });

  it("filtra por tipo", () => {
    const resultado = filtrarTransacoes(transacoes, {
      termo: "",
      tipo: "receita",
    });

    expect(resultado).toHaveLength(1);
    expect(resultado[0]?.tipo).toBe("receita");
  });
});
