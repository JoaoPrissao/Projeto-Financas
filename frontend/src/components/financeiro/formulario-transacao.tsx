"use client";

import type { Categoria, Conta } from "@/types/financeiro";

type FormularioTransacaoProps = {
  categorias: Categoria[];
  contas: Conta[];
};

export function FormularioTransacao({
  categorias,
  contas,
}: FormularioTransacaoProps) {
  return (
    <form className="grid gap-5 rounded-xl border border-border bg-card p-5 sm:p-6">
      <label className="grid gap-2" htmlFor="tipo-transacao">
        <span className="text-sm font-semibold">Tipo</span>
        <select
          id="tipo-transacao"
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        >
          <option value="despesa">Despesa</option>
          <option value="receita">Receita</option>
          <option value="transferencia">Transferencia</option>
        </select>
      </label>
      <label className="grid gap-2">
        <span className="text-sm font-semibold">Descricao</span>
        <input
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
          placeholder="Ex: Mercado"
          required
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2">
          <span className="text-sm font-semibold">Valor</span>
          <input
            type="number"
            min="0"
            step="0.01"
            className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            placeholder="0,00"
            required
          />
        </label>
        <label className="grid gap-2">
          <span className="text-sm font-semibold">Data</span>
          <input
            type="date"
            className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            defaultValue="2026-07-09"
            required
          />
        </label>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2" htmlFor="categoria-transacao">
          <span className="text-sm font-semibold">Categoria</span>
          <select
            id="categoria-transacao"
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            defaultValue=""
          >
            <option value="">Selecione uma categoria</option>
            {categorias.map((categoria) => (
              <option key={categoria.id} value={categoria.id}>
                {categoria.nome}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-2" htmlFor="conta-transacao">
          <span className="text-sm font-semibold">Conta</span>
          <select
            id="conta-transacao"
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            defaultValue=""
            required
          >
            <option value="">Selecione uma conta</option>
            {contas.map((conta) => (
              <option key={conta.id} value={conta.id}>
                {conta.nome}
              </option>
            ))}
          </select>
        </label>
      </div>
      <button
        type="submit"
        className="rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90"
      >
        Registrar transacao
      </button>
    </form>
  );
}
