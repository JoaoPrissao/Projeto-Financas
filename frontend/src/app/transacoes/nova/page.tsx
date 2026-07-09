import { FormularioTransacao } from "@/components/financeiro/formulario-transacao";
import { AppShell } from "@/components/layout/app-shell";

export default function NovaTransacaoPage() {
  return (
    <AppShell ativo="nova-transacao">
      <div className="mx-auto max-w-3xl space-y-6">
        <section>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Lancamento rapido
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Nova transacao
          </h1>
        </section>
        <FormularioTransacao />
      </div>
    </AppShell>
  );
}
