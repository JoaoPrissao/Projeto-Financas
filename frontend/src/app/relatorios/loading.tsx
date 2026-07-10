import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function RelatoriosLoading() {
  return (
    <AppShell ativo="relatorios">
      <EstadoTela
        variante="loading"
        titulo="Carregando relatorios"
        descricao="Montando evolucao mensal, categorias e leituras do periodo."
      />
    </AppShell>
  );
}
