import { FormularioConta } from "@/components/financeiro/formulario-conta";
import { AppShell } from "@/components/layout/app-shell";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";
import { formatarMoeda } from "@/lib/formatacao";

const rotulosTipoConta = {
  corrente: "Conta corrente",
  poupanca: "Poupança",
  carteira: "Carteira",
  cartao_credito: "Cartão de crédito",
};

export default async function ContasPage() {
  const sessao = await obterSessaoAtual();
  const contas = await comAuthOuLogin(() =>
    fonteDados.listarContas(sessao?.access_token),
  );

  return (
    <AppShell ativo="contas">
      <div className="space-y-6">
        <section>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Carteira
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">Contas</h1>
        </section>

        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(320px,420px)]">
          <section className="space-y-3">
            {contas.map((conta) => (
              <article
                key={conta.id}
                className="rounded-xl border border-border bg-card p-4"
              >
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 className="text-base font-semibold">{conta.nome}</h2>
                    <p className="mt-1 text-sm text-muted-foreground">
                      {rotulosTipoConta[conta.tipo]}
                    </p>
                  </div>
                  <p className="font-mono text-lg font-semibold">
                    {formatarMoeda(conta.saldo)}
                  </p>
                </div>

                {conta.tipo === "cartao_credito" ? (
                  <dl className="mt-4 grid gap-3 text-sm text-muted-foreground sm:grid-cols-3">
                    <div>
                      <dt className="font-medium text-foreground">Limite</dt>
                      <dd className="font-mono">
                        {formatarMoeda(conta.limite ?? 0)}
                      </dd>
                    </div>
                    <div>
                      <dt className="font-medium text-foreground">Fecha</dt>
                      <dd>Dia {conta.dia_fechamento}</dd>
                    </div>
                    <div>
                      <dt className="font-medium text-foreground">Vence</dt>
                      <dd>Dia {conta.dia_vencimento}</dd>
                    </div>
                  </dl>
                ) : null}
              </article>
            ))}
          </section>

          <section className="space-y-3">
            <h2 className="text-lg font-semibold tracking-tight">Nova conta</h2>
            <FormularioConta />
          </section>
        </div>
      </div>
    </AppShell>
  );
}
