import type { ResumoFinanceiro, Transacao } from "@/types/financeiro";

export function formatarMoeda(valor: number): string {
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: "BRL",
  })
    .format(valor)
    .replace(/\u00a0/g, " ");
}

export function formatarData(dataISO: string): string {
  const [ano, mes, dia] = dataISO.split("-");
  return `${dia}/${mes}/${ano}`;
}

export function calcularResumo(transacoes: Transacao[]): ResumoFinanceiro {
  return transacoes.reduce<ResumoFinanceiro>(
    (resumo, transacao) => {
      if (transacao.tipo === "receita") {
        resumo.receitas += transacao.valor;
      }

      if (transacao.tipo === "despesa") {
        resumo.despesas += transacao.valor;
      }

      resumo.resultado = resumo.receitas - resumo.despesas;
      resumo.quantidade += 1;
      return resumo;
    },
    {
      receitas: 0,
      despesas: 0,
      resultado: 0,
      quantidade: 0,
    },
  );
}
