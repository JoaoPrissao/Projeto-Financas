import { describe, expect, it } from "vitest";
import { obterFonteDados } from "@/lib/api/config";
import {
  listarTransacoes,
  obterDadosDashboard,
  obterDadosOrcamentos,
  obterDadosRelatorios,
} from "@/lib/api/financeiro";

describe("camada de dados financeiros", () => {
  it("usa mock como fonte padrao quando a variavel nao esta definida", () => {
    expect(obterFonteDados()).toBe("mock");
  });

  it("normaliza fonte invalida para mock", () => {
    expect(obterFonteDados("qualquer-coisa")).toBe("mock");
  });

  it("retorna transacoes mockadas pela fronteira de dados", async () => {
    const transacoes = await listarTransacoes();

    expect(transacoes).toHaveLength(6);
    expect(transacoes[0]).toMatchObject({
      id: "t6",
      descricao: "Reserva de emergencia",
      tipo: "transferencia",
    });
  });

  it("calcula dados do dashboard a partir dos mocks", async () => {
    const dados = await obterDadosDashboard();

    expect(dados.resumo).toEqual({
      receitas: 5200,
      despesas: 2634.55,
      resultado: 2565.45,
      quantidade: 6,
    });
    expect(dados.ultimasTransacoes).toHaveLength(4);
    expect(dados.meses).toEqual(["fev", "mar", "abr", "mai", "jun", "jul"]);
  });

  it("agrega dados de relatorios para a tela", async () => {
    const dados = await obterDadosRelatorios();

    expect(dados.totalDespesas).toBe(2634.55);
    expect(dados.resultadoAtual).toBe(2565.45);
    expect(dados.maiorValorMensal).toBe(5200);
  });

  it("agrega dados de orcamentos para a tela", async () => {
    const dados = await obterDadosOrcamentos();

    expect(dados.orcamentos).toHaveLength(4);
    expect(dados.limiteTotal).toBe(5420);
    expect(dados.usadoTotal).toBe(3999.2);
    expect(dados.disponivelTotal).toBe(1420.8);
    expect(dados.percentualTotal).toBe(74);
  });

  it("bloqueia modo api ate existir contrato do backend", async () => {
    await expect(listarTransacoes({ fonte: "api" })).rejects.toThrow(
      "Contrato de API financeira ainda nao publicado",
    );
  });
});
