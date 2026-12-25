"use client";

import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function TransacoesError({ reset }: { reset: () => void }) {
  return (
    <AppShell ativo="transacoes">
      <EstadoTela
        variante="erro"
        titulo="Não foi possível carregar as transações"
        descricao="Tente novamente para buscar o histórico financeiro."
        acao={{ label: "Tentar novamente", onClick: reset }}
      />
    </AppShell>
  );
}
