import { AppShell } from "@/components/layout/app-shell";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";
import { TransacoesClient } from "./transacoes-client";

export default async function TransacoesPage() {
  const sessao = await obterSessaoAtual();
  const transacoes = await comAuthOuLogin(() =>
    fonteDados.listarTransacoes({ limit: 200 }, sessao?.access_token),
  );

  return (
    <AppShell ativo="transacoes">
      <div className="space-y-6">
        <section>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Lançamentos
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Histórico de transações
          </h1>
        </section>
        <TransacoesClient transacoes={transacoes} />
      </div>
    </AppShell>
  );
}
