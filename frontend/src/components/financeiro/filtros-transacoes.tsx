"use client";

import type { TipoTransacao, Transacao } from "@/types/financeiro";

export type TipoFiltro = TipoTransacao | "todos";

export type FiltrosTransacoes = {
  termo: string;
  tipo: TipoFiltro;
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

    return bateTermo && bateTipo;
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
    <div className="grid gap-3 rounded-lg border border-border bg-card p-4 sm:grid-cols-[1fr_180px]">
      <input
        value={filtros.termo}
        onChange={(evento) => onChange({ ...filtros, termo: evento.target.value })}
        className="rounded-md border border-border bg-transparent px-3 py-2"
        placeholder="Buscar por descricao"
      />
      <select
        value={filtros.tipo}
        onChange={(evento) =>
          onChange({ ...filtros, tipo: evento.target.value as TipoFiltro })
        }
        className="rounded-md border border-border bg-transparent px-3 py-2"
      >
        <option value="todos">Todos os tipos</option>
        <option value="receita">Receitas</option>
        <option value="despesa">Despesas</option>
      </select>
    </div>
  );
}
