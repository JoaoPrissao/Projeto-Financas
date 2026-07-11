export type EvolucaoMensal = {
  mes: string;
  receitas: number;
  despesas: number;
};

export type GastoPorCategoria = {
  categoria: string;
  valor: number;
  percentual: number;
  cor: string;
};

export type OrcamentoMock = {
  nome: string;
  usado: number;
  limite: number;
};

export type InsightFinanceiro = {
  titulo: string;
  descricao: string;
  tom: "ambar" | "positivo" | "negativo";
};

export const evolucaoMensalMock: EvolucaoMensal[] = [
  { mes: "fev", receitas: 4800, despesas: 2920 },
  { mes: "mar", receitas: 5100, despesas: 3180 },
  { mes: "abr", receitas: 5200, despesas: 2840 },
  { mes: "mai", receitas: 5200, despesas: 3560 },
  { mes: "jun", receitas: 5200, despesas: 3020 },
  { mes: "jul", receitas: 5200, despesas: 2634.55 },
];

export const gastosPorCategoriaMock: GastoPorCategoria[] = [
  { categoria: "Moradia", valor: 1650, percentual: 62.6, cor: "#E4A93F" },
  { categoria: "Alimentacao", valor: 684.75, percentual: 26, cor: "#63B584" },
  { categoria: "Mobilidade", valor: 219.9, percentual: 8.3, cor: "#DE7160" },
  { categoria: "Servicos", valor: 79.9, percentual: 3.1, cor: "#8D8F94" },
];

export const orcamentosMock: OrcamentoMock[] = [
  { nome: "Essenciais", usado: 2554.65, limite: 3200 },
  { nome: "Cartao principal", usado: 904.65, limite: 1500 },
  { nome: "Assinaturas", usado: 79.9, limite: 220 },
];

export const insightsFinanceirosMock: InsightFinanceiro[] = [
  {
    titulo: "Resultado positivo",
    descricao: "Julho ainda fecha com sobra de caixa mesmo depois dos gastos fixos.",
    tom: "positivo",
  },
  {
    titulo: "Moradia concentrada",
    descricao: "Moradia representa mais da metade das despesas do periodo.",
    tom: "ambar",
  },
  {
    titulo: "Servicos controlados",
    descricao: "Assinaturas estao abaixo do limite mockado para o mes.",
    tom: "positivo",
  },
];
