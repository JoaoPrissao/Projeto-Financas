"use client";

import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function ConfiguracoesError({ reset }: { reset: () => void }) {
  return (
    <AppShell ativo="configuracoes">
      <EstadoTela
        variante="erro"
        titulo="Não foi possível carregar as configurações"
        descricao="Tente novamente. Se o problema continuar, confira se a fonte de dados do frontend está disponível."
        acao={{ label: "Tentar novamente", onClick: reset }}
      />
    </AppShell>
  );
}
