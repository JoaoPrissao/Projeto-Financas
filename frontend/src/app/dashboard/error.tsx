"use client";

import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function DashboardError({ reset }: { reset: () => void }) {
  return (
    <AppShell ativo="dashboard">
      <EstadoTela
        variante="erro"
        titulo="Nao foi possivel carregar o dashboard"
        descricao="Tente novamente. Se o problema continuar, confira se a fonte de dados do frontend esta disponivel."
        acao={{ label: "Tentar novamente", onClick: reset }}
      />
    </AppShell>
  );
}
