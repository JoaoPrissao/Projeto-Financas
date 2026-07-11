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
  {
    id: "t3",
    tipo: "transferencia",
    descricao: "Reserva",
    valor: 200,
    categoria: null,
    conta: "Conta corrente",
    data: "2026-07-15",
  },
];

describe("filtrarTransacoes", () => {
  it("filtra por termo na descricao", () => {
    const resultado = filtrarTransacoes(transacoes, {
      termo: "merc",
      tipo: "todos",
      data_inicio: "",
      data_fim: "",
    });

    expect(resultado).toHaveLength(1);
    expect(resultado[0]?.descricao).toBe("Mercado");
  });

  it("filtra por tipo", () => {
    const resultado = filtrarTransacoes(transacoes, {
      termo: "",
      tipo: "receita",
      data_inicio: "",
      data_fim: "",
    });

    expect(resultado).toHaveLength(1);
    expect(resultado[0]?.tipo).toBe("receita");
  });

  it("filtra por intervalo de datas", () => {
    const resultado = filtrarTransacoes(transacoes, {
      termo: "",
      tipo: "todos",
      data_inicio: "2026-07-10",
      data_fim: "2026-07-31",
    });

    expect(resultado).toHaveLength(1);
    expect(resultado[0]?.descricao).toBe("Reserva");
  });
});
