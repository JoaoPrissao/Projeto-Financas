import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";
import { calcularResumo } from "@/lib/formatacao";
import type { GastoPorCategoria } from "@/lib/relatorios-mock";
import type {
  EvolucaoMensal,
  GranularidadeRelatorio,
  InsightFinanceiro,
  Orcamento,
  ResumoFinanceiro,
  Transacao,
} from "@/types/financeiro";

type OpcoesFonte = {
  accessToken?: string;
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
  insightsFinanceiros: InsightFinanceiro[];
  totalDespesas: number;
  resultadoAtual: number;
  maiorValorMensal: number;
};

export type DadosOrcamentos = {
  orcamentos: Orcamento[];
  limiteTotal: number;
  usadoTotal: number;
  disponivelTotal: number;
  percentualTotal: number;
};

function arredondarCentavos(valor: number): number {
  return Math.round(valor * 100) / 100;
}

async function resolverAccessToken(opcoes?: OpcoesFonte): Promise<string | undefined> {
  return opcoes?.accessToken ?? (await obterSessaoAtual())?.access_token;
}

export async function listarTransacoes(opcoes?: OpcoesFonte): Promise<Transacao[]> {
  const accessToken = await resolverAccessToken(opcoes);
  return fonteDados.listarTransacoes({ limit: 200 }, accessToken);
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
  opcoes?: OpcoesFonte & { granularidade?: GranularidadeRelatorio },
): Promise<DadosRelatorios> {
  const accessToken = await resolverAccessToken(opcoes);
  const granularidade = opcoes?.granularidade ?? "mes";

  const [evolucao, categorias, insights] = await Promise.all([
    fonteDados.listarEvolucao(accessToken),
    fonteDados.listarRelatorioCategorias({ granularidade }, accessToken),
    fonteDados.listarInsights(accessToken),
  ]);

  const despesas = categorias.filter((categoria) => categoria.tipo === "despesa");
  const totalDespesas = despesas.reduce(
    (total, categoria) => total + categoria.total,
    0,
  );
  const gastosPorCategoria: GastoPorCategoria[] = despesas.map((categoria) => ({
    categoria: categoria.categoria ?? "Sem categoria",
    valor: arredondarCentavos(categoria.total),
    percentual:
      totalDespesas > 0
        ? Math.round((categoria.total / totalDespesas) * 1000) / 10
        : 0,
    cor: categoria.cor ?? "#8D8F94",
  }));
  const mesAtual = evolucao.at(-1);
  const maiorValorMensal = Math.max(
    1,
    ...evolucao.flatMap((item) => [item.receitas, item.despesas]),
  );

  return {
    evolucaoMensal: evolucao,
    gastosPorCategoria,
    insightsFinanceiros: insights,
    totalDespesas: arredondarCentavos(totalDespesas),
    resultadoAtual: mesAtual
      ? arredondarCentavos(mesAtual.receitas - mesAtual.despesas)
      : 0,
    maiorValorMensal,
  };
}

export async function obterDadosOrcamentos(
  opcoes?: OpcoesFonte,
): Promise<DadosOrcamentos> {
  const accessToken = await resolverAccessToken(opcoes);
  const orcamentos = await fonteDados.listarOrcamentos(accessToken);

  const limiteTotal = orcamentos.reduce(
    (total, orcamento) => total + orcamento.limite,
    0,
  );
  const usadoTotal = orcamentos.reduce(
    (total, orcamento) => total + orcamento.usado,
    0,
  );

  return {
    orcamentos,
    limiteTotal: arredondarCentavos(limiteTotal),
    usadoTotal: arredondarCentavos(usadoTotal),
    disponivelTotal: arredondarCentavos(limiteTotal - usadoTotal),
    percentualTotal:
      limiteTotal > 0 ? Math.round((usadoTotal / limiteTotal) * 100) : 0,
  };
}
