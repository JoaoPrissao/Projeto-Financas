"use client";

import { useActionState } from "react";
import {
  criarOrcamentoAction,
  type EstadoFormularioOrcamento,
} from "@/app/orcamentos/actions";
import type { Categoria } from "@/types/financeiro";

const estadoInicial: EstadoFormularioOrcamento = {};

export function FormularioOrcamento({
  categorias,
}: {
  categorias: Categoria[];
}) {
  const [estado, formAction, pendente] = useActionState(
    criarOrcamentoAction,
    estadoInicial,
  );

  return (
    <form
      action={formAction}
      aria-label="Novo orçamento"
      className="grid gap-5 rounded-xl border border-border bg-card p-5 sm:p-6"
    >
      <label className="grid gap-2" htmlFor="categoria-orcamento">
        <span className="text-sm font-semibold">Categoria</span>
        <select
          id="categoria-orcamento"
          name="categoria"
          required
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        >
          {categorias.map((categoria) => (
            <option key={categoria.id} value={categoria.nome}>
              {categoria.nome}
            </option>
          ))}
        </select>
      </label>

      <label className="grid gap-2" htmlFor="limite-orcamento">
        <span className="text-sm font-semibold">Limite mensal</span>
        <input
          id="limite-orcamento"
          name="limite"
          type="number"
          min="0"
          step="0.01"
          placeholder="0,00"
          required
          className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        />
      </label>

      {estado.erro ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm font-medium text-destructive"
        >
          {estado.erro}
        </p>
      ) : null}

      <button
        type="submit"
        disabled={pendente}
        className="rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90"
      >
        {pendente ? "Salvando..." : "Criar orçamento"}
      </button>
    </form>
  );
}
