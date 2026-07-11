import { HistoricoTransacoes } from "@/components/financeiro/historico-transacoes";
import { AppShell } from "@/components/layout/app-shell";
import { fonteDados } from "@/lib/fontes-dados";

export default async function TransacoesPage() {
  const transacoes = await fonteDados.listarTransacoes({ limit: 200 });

  return (
    <AppShell>
      <div className="space-y-6">
        <section>
          <p className="text-sm text-muted-foreground">Lancamentos</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-normal">
            Historico de transacoes
          </h1>
        </section>
        <HistoricoTransacoes transacoesIniciais={transacoes} />
      </div>
    </AppShell>
  );
}
