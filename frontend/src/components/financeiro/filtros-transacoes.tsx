"use client";

import type { TipoTransacao, Transacao } from "@/types/financeiro";

export type TipoFiltro = TipoTransacao | "todos";

export type FiltrosTransacoes = {
  termo: string;
  tipo: TipoFiltro;
  data_inicio: string;
  data_fim: string;
};

export function filtrarTransacoes(
  transacoes: Transacao[],
  filtros: FiltrosTransacoes,
): Transacao[] {
  const termoNormalizado = filtros.termo.trim().toLowerCase();

  return transacoes.filter((transacao) => {
    const bateTermo =
      termoNormalizado.length === 0 ||
      transacao.descricao.toLowerCase().includes(termoNormalizado);
    const bateTipo = filtros.tipo === "todos" || transacao.tipo === filtros.tipo;
    const bateInicio =
      filtros.data_inicio.length === 0 || transacao.data >= filtros.data_inicio;
    const bateFim =
      filtros.data_fim.length === 0 || transacao.data <= filtros.data_fim;

    return bateTermo && bateTipo && bateInicio && bateFim;
  });
}

type FiltrosTransacoesProps = {
  filtros: FiltrosTransacoes;
  onChange: (filtros: FiltrosTransacoes) => void;
};

export function ControlesFiltrosTransacoes({
  filtros,
  onChange,
}: FiltrosTransacoesProps) {
  return (
    <div className="grid gap-3 rounded-xl border border-border bg-card p-4 md:grid-cols-[1fr_190px_150px_150px]">
      <input
        value={filtros.termo}
        onChange={(evento) => onChange({ ...filtros, termo: evento.target.value })}
        className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        placeholder="Buscar por descricao"
      />
      <select
        value={filtros.tipo}
        onChange={(evento) =>
          onChange({ ...filtros, tipo: evento.target.value as TipoFiltro })
        }
        className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
      >
        <option value="todos">Todos os tipos</option>
        <option value="receita">Receitas</option>
        <option value="despesa">Despesas</option>
        <option value="transferencia">Transferencias</option>
      </select>
      <input
        type="date"
        value={filtros.data_inicio}
        onChange={(evento) =>
          onChange({ ...filtros, data_inicio: evento.target.value })
        }
        className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        aria-label="Data inicial"
      />
      <input
        type="date"
        value={filtros.data_fim}
        onChange={(evento) =>
          onChange({ ...filtros, data_fim: evento.target.value })
        }
        className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        aria-label="Data final"
      />
    </div>
  );
}
