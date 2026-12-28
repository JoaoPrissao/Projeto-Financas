import { FormularioTransacao } from "@/components/financeiro/formulario-transacao";
import { AppShell } from "@/components/layout/app-shell";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";

export default async function NovaTransacaoPage() {
  const sessao = await obterSessaoAtual();
  const [categorias, contas] = await comAuthOuLogin(() =>
    Promise.all([
      fonteDados.listarCategorias(sessao?.access_token),
      fonteDados.listarContas(sessao?.access_token),
    ]),
  );

  return (
    <AppShell ativo="nova-transacao">
      <div className="mx-auto max-w-3xl space-y-6">
        <section>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Lançamento rápido
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Nova transação
          </h1>
        </section>
        <FormularioTransacao categorias={categorias} contas={contas} />
      </div>
    </AppShell>
  );
}
