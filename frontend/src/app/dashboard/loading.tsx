import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function DashboardLoading() {
  return (
    <AppShell ativo="dashboard">
      <EstadoTela
        variante="loading"
        titulo="Carregando dashboard"
        descricao="Buscando indicadores, últimas transações e leitura do mês."
      />
    </AppShell>
  );
}
