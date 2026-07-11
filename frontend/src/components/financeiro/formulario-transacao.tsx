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
    <form className="grid gap-4 rounded-lg border border-border bg-card p-5">
      <label className="grid gap-2" htmlFor="tipo-transacao">
        <span className="text-sm font-medium">Tipo</span>
        <select
          id="tipo-transacao"
          className="rounded-md border border-border bg-transparent px-3 py-2"
        >
          <option value="despesa">Despesa</option>
          <option value="receita">Receita</option>
          <option value="transferencia">Transferencia</option>
        </select>
      </label>
      <label className="grid gap-2">
        <span className="text-sm font-medium">Descricao</span>
        <input
          className="rounded-md border border-border bg-transparent px-3 py-2"
          placeholder="Ex: Mercado"
          required
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2">
          <span className="text-sm font-medium">Valor</span>
          <input
            type="number"
            min="0"
            step="0.01"
            className="rounded-md border border-border bg-transparent px-3 py-2"
            placeholder="0,00"
            required
          />
        </label>
        <label className="grid gap-2">
          <span className="text-sm font-medium">Data</span>
          <input
            type="date"
            className="rounded-md border border-border bg-transparent px-3 py-2"
            defaultValue="2026-07-09"
            required
          />
        </label>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2" htmlFor="categoria-transacao">
          <span className="text-sm font-medium">Categoria</span>
          <select
            id="categoria-transacao"
            className="rounded-md border border-border bg-transparent px-3 py-2"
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
          <span className="text-sm font-medium">Conta</span>
          <select
            id="conta-transacao"
            className="rounded-md border border-border bg-transparent px-3 py-2"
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
        className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
      >
        Registrar transacao
      </button>
    </form>
  );
}
