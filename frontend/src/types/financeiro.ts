export type TipoTransacao = "receita" | "despesa";

export type Transacao = {
  id: string;
  tipo: TipoTransacao;
  descricao: string;
  valor: number;
  categoria: string;
  conta: string;
  data: string;
};

export type ResumoFinanceiro = {
  receitas: number;
  despesas: number;
  resultado: number;
  quantidade: number;
};
