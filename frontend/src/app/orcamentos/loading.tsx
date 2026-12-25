import { AppShell } from "@/components/layout/app-shell";
import { EstadoTela } from "@/components/ui/estado-tela";

export default function OrcamentosLoading() {
  return (
    <AppShell ativo="orcamentos">
      <EstadoTela
        variante="loading"
        titulo="Carregando orçamentos"
        descricao="Calculando limites, uso atual e alertas por envelope."
      />
    </AppShell>
  );
}
