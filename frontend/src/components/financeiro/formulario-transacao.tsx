"use client";

import { useActionState, useMemo, useState } from "react";
import {
  criarTransacaoAction,
  type EstadoFormularioTransacao,
} from "@/app/transacoes/nova/actions";
import type { Categoria, Conta } from "@/types/financeiro";

type FormularioTransacaoProps = {
  categorias: Categoria[];
  contas: Conta[];
};

const estadoInicial: EstadoFormularioTransacao = {};

export function FormularioTransacao({
  categorias,
  contas,
}: FormularioTransacaoProps) {
  const [tipo, setTipo] = useState<"despesa" | "receita">("despesa");
  const [estado, formAction, pendente] = useActionState(
    criarTransacaoAction,
    estadoInicial,
  );
  const categoriasFiltradas = useMemo(
    () => categorias.filter((categoria) => categoria.tipo === tipo),
    [categorias, tipo],
  );

  return (
    <form
      action={formAction}
      className="grid gap-5 rounded-xl border border-border bg-card p-5 sm:p-6"
    >
      <label className="grid gap-2" htmlFor="tipo-transacao">
        <span className="text-sm font-semibold">Tipo</span>
        <select
          id="tipo-transacao"
          name="tipo"
          value={tipo}
          onChange={(event) =>
            setTipo(event.currentTarget.value as "despesa" | "receita")
          }
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        >
          <option value="despesa">Despesa</option>
          <option value="receita">Receita</option>
        </select>
      </label>
      <label className="grid gap-2" htmlFor="descricao-transacao">
        <span className="text-sm font-semibold">Descrição</span>
        <input
          id="descricao-transacao"
          name="descricao"
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
          placeholder="Ex: Mercado"
          required
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2" htmlFor="valor-transacao">
          <span className="text-sm font-semibold">Valor</span>
          <input
            id="valor-transacao"
            name="valor"
            type="number"
            min="0"
            step="0.01"
            className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            placeholder="0,00"
            required
          />
        </label>
        <label className="grid gap-2" htmlFor="data-transacao">
          <span className="text-sm font-semibold">Data</span>
          <input
            id="data-transacao"
            name="data"
            type="date"
            className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            defaultValue={new Date().toISOString().slice(0, 10)}
            required
          />
        </label>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2" htmlFor="categoria-transacao">
          <span className="text-sm font-semibold">Categoria</span>
          <select
            id="categoria-transacao"
            name="categoria"
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            defaultValue=""
          >
            <option value="">Selecione uma categoria</option>
            {categoriasFiltradas.map((categoria) => (
              <option key={categoria.id} value={categoria.nome}>
                {categoria.nome}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-2" htmlFor="conta-transacao">
          <span className="text-sm font-semibold">Conta</span>
          <select
            id="conta-transacao"
            name="conta"
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            defaultValue=""
            required
          >
            <option value="">Selecione uma conta</option>
            {contas.map((conta) => (
              <option key={conta.id} value={conta.nome}>
                {conta.nome}
              </option>
            ))}
          </select>
        </label>
      </div>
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
        {pendente ? "Registrando..." : "Registrar transação"}
      </button>
    </form>
  );
}
