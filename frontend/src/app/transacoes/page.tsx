"use client";

import { useMemo, useState } from "react";
import {
  ControlesFiltrosTransacoes,
  filtrarTransacoes,
  type FiltrosTransacoes,
} from "@/components/financeiro/filtros-transacoes";
import { ListaTransacoes } from "@/components/financeiro/lista-transacoes";
import { AppShell } from "@/components/layout/app-shell";
import { transacoesMock } from "@/lib/dados-mock";

export default function TransacoesPage() {
  const [filtros, setFiltros] = useState<FiltrosTransacoes>({
    termo: "",
    tipo: "todos",
  });

  const transacoesFiltradas = useMemo(
    () => filtrarTransacoes(transacoesMock, filtros),
    [filtros],
  );

  return (
    <AppShell ativo="transacoes">
      <div className="space-y-6">
        <section>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Lancamentos
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Historico de transacoes
          </h1>
        </section>
        <ControlesFiltrosTransacoes filtros={filtros} onChange={setFiltros} />
        <ListaTransacoes transacoes={transacoesFiltradas} />
      </div>
    </AppShell>
  );
}
