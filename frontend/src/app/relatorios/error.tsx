"use client";

import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function RelatoriosError({ reset }: { reset: () => void }) {
  return (
    <AppShell ativo="relatorios">
      <EstadoTela
        variante="erro"
        titulo="Não foi possível carregar os relatórios"
        descricao="Tente novamente para reconstruir a leitura financeira do período."
        acao={{ label: "Tentar novamente", onClick: reset }}
      />
    </AppShell>
  );
}
