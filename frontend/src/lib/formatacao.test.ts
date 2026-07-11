import { describe, expect, it } from "vitest";
import { calcularResumo, formatarData, formatarMoeda } from "./formatacao";
import type { Transacao } from "@/types/financeiro";

describe("formatacao financeira", () => {
  it("formata moeda em reais no padrao pt-BR", () => {
    expect(formatarMoeda(1234.5)).toBe("R$ 1.234,50");
  });

  it("formata data ISO em dd/mm/aaaa", () => {
    expect(formatarData("2026-07-09")).toBe("09/07/2026");
  });

  it("calcula receitas, despesas e resultado", () => {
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
        valor: 650,
        categoria: "Alimentacao",
        conta: "Cartao",
        data: "2026-07-06",
      },
      {
        id: "t3",
        tipo: "transferencia",
        descricao: "Reserva para poupanca",
        valor: 200,
        categoria: null,
        conta: "Conta corrente",
        data: "2026-07-07",
        conta_id: "c1",
      },
    ];

    expect(calcularResumo(transacoes)).toEqual({
      receitas: 5000,
      despesas: 650,
      resultado: 4350,
      quantidade: 3,
    });
  });
});
