"use client";

import { useMemo, useState } from "react";
import {
  ControlesFiltrosTransacoes,
  filtrarTransacoes,
  type FiltrosTransacoes,
} from "@/components/financeiro/filtros-transacoes";
import { ListaTransacoes } from "@/components/financeiro/lista-transacoes";
import type { Transacao } from "@/types/financeiro";

type HistoricoTransacoesProps = {
  transacoesIniciais: Transacao[];
};

export function HistoricoTransacoes({
  transacoesIniciais,
}: HistoricoTransacoesProps) {
  const [filtros, setFiltros] = useState<FiltrosTransacoes>({
    termo: "",
    tipo: "todos",
    data_inicio: "",
    data_fim: "",
  });

  const transacoesFiltradas = useMemo(
    () => filtrarTransacoes(transacoesIniciais, filtros),
    [filtros, transacoesIniciais],
  );

  return (
    <>
      <ControlesFiltrosTransacoes filtros={filtros} onChange={setFiltros} />
      <ListaTransacoes transacoes={transacoesFiltradas} />
    </>
  );
}
