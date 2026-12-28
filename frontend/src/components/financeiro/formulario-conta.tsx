"use client";

import { useActionState, useState } from "react";
import {
  criarContaAction,
  type EstadoFormularioConta,
} from "@/app/contas/actions";
import type { TipoConta } from "@/types/financeiro";

const estadoInicial: EstadoFormularioConta = {};

export function FormularioConta() {
  const [tipo, setTipo] = useState<TipoConta>("corrente");
  const [estado, formAction, pendente] = useActionState(
    criarContaAction,
    estadoInicial,
  );
  const ehCartao = tipo === "cartao_credito";

  return (
    <form
      action={formAction}
      className="grid gap-5 rounded-xl border border-border bg-card p-5 sm:p-6"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2" htmlFor="nome-conta">
          <span className="text-sm font-semibold">Nome</span>
          <input
            id="nome-conta"
            name="nome"
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            placeholder="Ex: Conta corrente"
            required
          />
        </label>
        <label className="grid gap-2" htmlFor="tipo-conta">
          <span className="text-sm font-semibold">Tipo</span>
          <select
            id="tipo-conta"
            name="tipo"
            value={tipo}
            onChange={(event) => setTipo(event.currentTarget.value as TipoConta)}
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
          >
            <option value="corrente">Conta corrente</option>
            <option value="poupanca">Poupança</option>
            <option value="carteira">Carteira</option>
            <option value="cartao_credito">Cartão de crédito</option>
          </select>
        </label>
      </div>

      <label className="grid gap-2" htmlFor="saldo-inicial-conta">
        <span className="text-sm font-semibold">Saldo inicial</span>
        <input
          id="saldo-inicial-conta"
          name="saldo_inicial"
          type="number"
          step="0.01"
          defaultValue="0"
          className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
          required
        />
      </label>

      {ehCartao ? (
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="grid gap-2" htmlFor="limite-conta">
            <span className="text-sm font-semibold">Limite</span>
            <input
              id="limite-conta"
              name="limite"
              type="number"
              min="0"
              step="0.01"
              className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
              required
            />
          </label>
          <label className="grid gap-2" htmlFor="dia-fechamento-conta">
            <span className="text-sm font-semibold">Dia de fechamento</span>
            <input
              id="dia-fechamento-conta"
              name="dia_fechamento"
              type="number"
              min="1"
              max="28"
              className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
              required
            />
          </label>
          <label className="grid gap-2" htmlFor="dia-vencimento-conta">
            <span className="text-sm font-semibold">Dia de vencimento</span>
            <input
              id="dia-vencimento-conta"
              name="dia_vencimento"
              type="number"
              min="1"
              max="28"
              className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
              required
            />
          </label>
        </div>
      ) : null}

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
        {pendente ? "Salvando..." : "Criar conta"}
      </button>
    </form>
  );
}
