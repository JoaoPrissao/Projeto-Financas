import { describe, expect, it } from "vitest";
import {
  listarTransacoes,
  obterDadosDashboard,
  obterDadosOrcamentos,
  obterDadosRelatorios,
} from "@/lib/api/financeiro";

const ACCESS_TOKEN_TESTE = "token-de-teste";

describe("camada de dados financeiros", () => {
  it("retorna transacoes mockadas pela fronteira de dados", async () => {
    const transacoes = await listarTransacoes({ accessToken: ACCESS_TOKEN_TESTE });

    expect(transacoes).toHaveLength(6);
    expect(transacoes[0]).toMatchObject({
      id: "t6",
      descricao: "Reserva de emergencia",
      tipo: "transferencia",
    });
  });

  it("calcula dados do dashboard a partir dos mocks", async () => {
    const dados = await obterDadosDashboard({ accessToken: ACCESS_TOKEN_TESTE });

    expect(dados.resumo).toEqual({
      receitas: 5200,
      despesas: 2634.55,
      resultado: 2565.45,
      quantidade: 6,
    });
    expect(dados.ultimasTransacoes).toHaveLength(4);
    expect(dados.meses).toEqual(["fev", "mar", "abr", "mai", "jun", "jul"]);
  });

  it("agrega dados de relatorios a partir da fonte real", async () => {
    const dados = await obterDadosRelatorios({
      granularidade: "ano",
      accessToken: ACCESS_TOKEN_TESTE,
    });

    expect(dados.evolucaoMensal).toHaveLength(12);
    expect(dados.evolucaoMensal[11]).toMatchObject({
      ano: 2026,
      mes: 7,
      receitas: 5200,
    });
    expect(dados.gastosPorCategoria[0]).toEqual({
      categoria: "Moradia",
      valor: 1650,
      percentual: 62.6,
      cor: "#E4A93F",
    });
    expect("orcamentos" in dados).toBe(false);
    expect(dados.totalDespesas).toBe(2634.55);
    expect(dados.resultadoAtual).toBe(2565.45);
    expect(dados.maiorValorMensal).toBe(5200);
  });

  it("agrega orcamentos e totais a partir da fonte de dados", async () => {
    const dados = await obterDadosOrcamentos({
      accessToken: ACCESS_TOKEN_TESTE,
    });

    expect(dados.orcamentos).toHaveLength(4);
    expect(dados.limiteTotal).toBe(5000);
    expect(dados.usadoTotal).toBe(3640);
    expect(dados.disponivelTotal).toBe(1360);
    expect(dados.percentualTotal).toBe(73);
    expect(dados.orcamentos[0]).toMatchObject({
      status: "alerta",
      percentual: 80,
    });
  });
});
