"use client";

import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function TransacoesError({ reset }: { reset: () => void }) {
  return (
    <AppShell ativo="transacoes">
      <EstadoTela
        variante="erro"
        titulo="Nao foi possivel carregar as transacoes"
        descricao="Tente novamente para buscar o historico financeiro."
        acao={{ label: "Tentar novamente", onClick: reset }}
      />
    </AppShell>
  );
}
