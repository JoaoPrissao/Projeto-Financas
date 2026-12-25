"use client";

import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function OrcamentosError({ reset }: { reset: () => void }) {
  return (
    <AppShell ativo="orcamentos">
      <EstadoTela
        variante="erro"
        titulo="Não foi possível carregar os orçamentos"
        descricao="Tente novamente para atualizar limites e status dos envelopes."
        acao={{ label: "Tentar novamente", onClick: reset }}
      />
    </AppShell>
  );
}
