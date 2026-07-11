export type StatusOrcamento = "saudavel" | "atencao" | "critico";

export type OrcamentoDetalhadoMock = {
  id: string;
  nome: string;
  categoria: string;
  limite: number;
  usado: number;
  recorrencia: string;
  proximaRevisao: string;
};

export const orcamentosDetalhadosMock: OrcamentoDetalhadoMock[] = [
  {
    id: "orc-essenciais",
    nome: "Essenciais",
    categoria: "Moradia, alimentacao e contas fixas",
    limite: 3200,
    usado: 2554.65,
    recorrencia: "Mensal",
    proximaRevisao: "2026-07-31",
  },
  {
    id: "orc-cartao",
    nome: "Cartao principal",
    categoria: "Compras do dia a dia",
    limite: 1500,
    usado: 904.65,
    recorrencia: "Mensal",
    proximaRevisao: "2026-07-28",
  },
  {
    id: "orc-assinaturas",
    nome: "Assinaturas",
    categoria: "Software, streaming e servicos",
    limite: 220,
    usado: 79.9,
    recorrencia: "Mensal",
    proximaRevisao: "2026-07-25",
  },
  {
    id: "orc-lazer",
    nome: "Lazer",
    categoria: "Restaurantes, passeios e extras",
    limite: 500,
    usado: 460,
    recorrencia: "Mensal",
    proximaRevisao: "2026-07-30",
  },
];

export function calcularPercentualOrcamento(
  orcamento: Pick<OrcamentoDetalhadoMock, "limite" | "usado">,
): number {
  if (orcamento.limite <= 0) {
    return 0;
  }

  return Math.round((orcamento.usado / orcamento.limite) * 100);
}

export function calcularDisponivelOrcamento(
  orcamento: Pick<OrcamentoDetalhadoMock, "limite" | "usado">,
): number {
  return Math.max(orcamento.limite - orcamento.usado, 0);
}

export function obterStatusOrcamento(percentual: number): StatusOrcamento {
  if (percentual >= 90) {
    return "critico";
  }

  if (percentual >= 75) {
    return "atencao";
  }

  return "saudavel";
}
