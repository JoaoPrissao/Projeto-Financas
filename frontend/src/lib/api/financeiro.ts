import { fonteDados } from "@/lib/fontes-dados";
import { calcularResumo } from "@/lib/formatacao";
import {
  evolucaoMensalMock,
  gastosPorCategoriaMock,
  insightsFinanceirosMock,
  orcamentosMock,
  type EvolucaoMensal,
  type GastoPorCategoria,
  type InsightFinanceiro,
  type OrcamentoMock,
} from "@/lib/relatorios-mock";
import {
  orcamentosDetalhadosMock,
  type OrcamentoDetalhadoMock,
} from "@/lib/orcamentos-mock";
import type { ResumoFinanceiro, Transacao } from "@/types/financeiro";
import { obterFonteDados, type FonteDados } from "./config";

type OpcoesFonte = {
  fonte?: FonteDados;
};

export type DadosDashboard = {
  resumo: ResumoFinanceiro;
  ultimasTransacoes: Transacao[];
  gastosPorMes: number[];
  meses: string[];
};

export type DadosRelatorios = {
  evolucaoMensal: EvolucaoMensal[];
  gastosPorCategoria: GastoPorCategoria[];
  orcamentos: OrcamentoMock[];
  insightsFinanceiros: InsightFinanceiro[];
  totalDespesas: number;
  mesAtual: EvolucaoMensal | undefined;
  resultadoAtual: number;
  maiorValorMensal: number;
};

export type DadosOrcamentos = {
  orcamentos: OrcamentoDetalhadoMock[];
  limiteTotal: number;
  usadoTotal: number;
  disponivelTotal: number;
  percentualTotal: number;
};

function resolverFonte(opcoes?: OpcoesFonte): FonteDados {
  return opcoes?.fonte ?? obterFonteDados();
}

function garantirMock(opcoes?: OpcoesFonte): void {
  if (resolverFonte(opcoes) === "api") {
    throw new Error(
      "Contrato de API financeira ainda nao publicado. Use FINANCAS_DATA_SOURCE=mock.",
    );
  }
}

function arredondarCentavos(valor: number): number {
  return Math.round(valor * 100) / 100;
}

export async function listarTransacoes(opcoes?: OpcoesFonte): Promise<Transacao[]> {
  garantirMock(opcoes);
  return fonteDados.listarTransacoes({ limit: 200 });
}

export async function obterDadosDashboard(
  opcoes?: OpcoesFonte,
): Promise<DadosDashboard> {
  const transacoes = await listarTransacoes(opcoes);

  return {
    resumo: calcularResumo(transacoes),
    ultimasTransacoes: transacoes.slice(0, 4),
    gastosPorMes: [55, 70, 48, 82, 64, 76],
    meses: ["fev", "mar", "abr", "mai", "jun", "jul"],
  };
}

export async function obterDadosRelatorios(
  opcoes?: OpcoesFonte,
): Promise<DadosRelatorios> {
  garantirMock(opcoes);

  const totalDespesas = gastosPorCategoriaMock.reduce(
    (total, item) => total + item.valor,
    0,
  );
  const mesAtual = evolucaoMensalMock.at(-1);

  return {
    evolucaoMensal: evolucaoMensalMock,
    gastosPorCategoria: gastosPorCategoriaMock,
    orcamentos: orcamentosMock,
    insightsFinanceiros: insightsFinanceirosMock,
    totalDespesas: arredondarCentavos(totalDespesas),
    mesAtual,
    resultadoAtual: mesAtual
      ? arredondarCentavos(mesAtual.receitas - mesAtual.despesas)
      : 0,
    maiorValorMensal: Math.max(
      ...evolucaoMensalMock.flatMap((item) => [item.receitas, item.despesas]),
    ),
  };
}

export async function obterDadosOrcamentos(
  opcoes?: OpcoesFonte,
): Promise<DadosOrcamentos> {
  garantirMock(opcoes);

  const limiteTotal = orcamentosDetalhadosMock.reduce(
    (total, orcamento) => total + orcamento.limite,
    0,
  );
  const usadoTotal = orcamentosDetalhadosMock.reduce(
    (total, orcamento) => total + orcamento.usado,
    0,
  );
  const disponivelTotal = limiteTotal - usadoTotal;

  return {
    orcamentos: orcamentosDetalhadosMock,
    limiteTotal,
    usadoTotal: arredondarCentavos(usadoTotal),
    disponivelTotal: arredondarCentavos(Math.max(disponivelTotal, 0)),
    percentualTotal: Math.round((usadoTotal / limiteTotal) * 100),
  };
}
