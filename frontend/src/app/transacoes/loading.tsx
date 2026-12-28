import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function TransacoesLoading() {
  return (
    <AppShell ativo="transacoes">
      <EstadoTela
        variante="loading"
        titulo="Carregando transações"
        descricao="Preparando histórico, filtros e valores do período."
      />
    </AppShell>
  );
}
