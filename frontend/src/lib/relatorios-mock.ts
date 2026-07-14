export type GastoPorCategoria = {
  categoria: string;
  valor: number;
  percentual: number;
  cor: string;
};

export type InsightFinanceiro = {
  titulo: string;
  descricao: string;
  tom: "ambar" | "positivo" | "negativo";
};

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
    descricao: "Assinaturas estao abaixo do limite demo para o mes.",
    tom: "positivo",
  },
];
