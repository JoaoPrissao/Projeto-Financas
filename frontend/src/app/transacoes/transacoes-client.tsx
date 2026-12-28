"use client";

import { useMemo, useState } from "react";
import {
  ControlesFiltrosTransacoes,
  filtrarTransacoes,
  type FiltrosTransacoes,
} from "@/components/financeiro/filtros-transacoes";
import { ListaTransacoes } from "@/components/financeiro/lista-transacoes";
import type { Transacao } from "@/types/financeiro";

type TransacoesClientProps = {
  transacoes: Transacao[];
};

export function TransacoesClient({ transacoes }: TransacoesClientProps) {
  const [filtros, setFiltros] = useState<FiltrosTransacoes>({
    termo: "",
    tipo: "todos",
    data_inicio: "",
    data_fim: "",
  });

  const transacoesFiltradas = useMemo(
    () => filtrarTransacoes(transacoes, filtros),
    [filtros, transacoes],
  );

  return (
    <>
      <ControlesFiltrosTransacoes filtros={filtros} onChange={setFiltros} />
      <ListaTransacoes
        transacoes={transacoesFiltradas}
        vazio={{
          titulo: "Nenhum resultado encontrado",
          descricao: "Ajuste busca ou tipo para ampliar o histórico exibido.",
        }}
      />
    </>
  );
}
