import { FormularioTransacao } from "@/components/financeiro/formulario-transacao";
import { AppShell } from "@/components/layout/app-shell";
import { fonteDados } from "@/lib/fontes-dados";

export default async function NovaTransacaoPage() {
  const [categorias, contas] = await Promise.all([
    fonteDados.listarCategorias(),
    fonteDados.listarContas(),
  ]);

  return (
    <AppShell>
      <div className="mx-auto max-w-3xl space-y-6">
        <section>
          <p className="text-sm text-muted-foreground">Lancamento rapido</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-normal">
            Nova transacao
          </h1>
        </section>
        <FormularioTransacao categorias={categorias} contas={contas} />
      </div>
    </AppShell>
  );
}
