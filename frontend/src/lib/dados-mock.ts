import type { Transacao } from "@/types/financeiro";

export const transacoesMock: Transacao[] = [
  {
    id: "t1",
    tipo: "receita",
    descricao: "Salario",
    valor: 5200,
    categoria: "Renda",
    conta: "Conta corrente",
    data: "2026-07-05",
  },
  {
    id: "t2",
    tipo: "despesa",
    descricao: "Aluguel",
    valor: 1650,
    categoria: "Moradia",
    conta: "Conta corrente",
    data: "2026-07-06",
  },
  {
    id: "t3",
    tipo: "despesa",
    descricao: "Mercado",
    valor: 684.75,
    categoria: "Alimentacao",
    conta: "Cartao principal",
    data: "2026-07-07",
  },
  {
    id: "t4",
    tipo: "despesa",
    descricao: "Transporte",
    valor: 219.9,
    categoria: "Mobilidade",
    conta: "Cartao principal",
    data: "2026-07-08",
  },
  {
    id: "t5",
    tipo: "despesa",
    descricao: "Assinatura de software",
    valor: 79.9,
    categoria: "Servicos",
    conta: "Cartao virtual",
    data: "2026-06-28",
  },
];
