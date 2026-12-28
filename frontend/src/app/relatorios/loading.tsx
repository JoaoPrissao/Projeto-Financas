import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function RelatoriosLoading() {
  return (
    <AppShell ativo="relatorios">
      <EstadoTela
        variante="loading"
        titulo="Carregando relatórios"
        descricao="Montando evolução mensal, categorias e leituras do período."
      />
    </AppShell>
  );
}
