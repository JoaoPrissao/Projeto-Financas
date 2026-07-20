import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function ConfiguracoesLoading() {
  return (
    <AppShell ativo="configuracoes">
      <EstadoTela
        variante="loading"
        titulo="Carregando configurações"
        descricao="Buscando o status do canal de WhatsApp e suas contas."
      />
    </AppShell>
  );
}
