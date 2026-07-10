import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function TransacoesLoading() {
  return (
    <AppShell ativo="transacoes">
      <EstadoTela
        variante="loading"
        titulo="Carregando transacoes"
        descricao="Preparando historico, filtros e valores do periodo."
      />
    </AppShell>
  );
}
