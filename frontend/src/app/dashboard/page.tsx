import Link from "next/link";
import { CartaoKpi } from "@/components/financeiro/cartao-kpi";
import { ListaTransacoes } from "@/components/financeiro/lista-transacoes";
import { AppShell } from "@/components/layout/app-shell";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterDadosDashboard } from "@/lib/api/financeiro";
import { ehModoApi } from "@/lib/fontes-dados/modo";
import { formatarMoeda } from "@/lib/formatacao";

export default async function DashboardPage() {
  const { resumo, ultimasTransacoes, gastosPorMes, meses } = await comAuthOuLogin(
    () => obterDadosDashboard(),
  );
  const exibirAvisoDemo = !ehModoApi();

  return (
    <AppShell ativo="dashboard">
      <div className="space-y-8">
        <section className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
              Visao geral
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">
              Dashboard financeiro
            </h1>
          </div>
          <Link
            href="/transacoes/nova"
            className="inline-flex rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90 lg:hidden"
          >
            Nova transacao
          </Link>
        </section>

        <section className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <CartaoKpi
            titulo="Resultado do mes"
            valor={formatarMoeda(resumo.resultado)}
            descricao="Receitas menos despesas"
            tom={resumo.resultado >= 0 ? "positivo" : "negativo"}
          />
          <CartaoKpi
            titulo="Receitas"
            valor={formatarMoeda(resumo.receitas)}
            descricao="Entradas registradas"
            tom="positivo"
          />
          <CartaoKpi
            titulo="Despesas"
            valor={formatarMoeda(resumo.despesas)}
            descricao="Saidas registradas"
            tom="negativo"
          />
          <CartaoKpi
            titulo="Lancamentos"
            valor={String(resumo.quantidade)}
            descricao="Lancamentos no periodo"
            tom="neutro"
          />
        </section>

        <section className="grid gap-4 xl:grid-cols-[360px_1fr]">
          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Gastos - 6 meses
            </p>
            <div className="mt-5 flex h-36 items-end gap-4">
              {gastosPorMes.map((altura, indice) => (
                <div
                  key={meses[indice]}
                  className="flex h-full flex-1 flex-col items-center justify-end gap-2"
                >
                  <div
                    className={`w-full rounded-t-sm ${
                      indice === gastosPorMes.length - 1 ? "bg-primary" : "bg-[#26282D]"
                    }`}
                    style={{ height: `${altura}%` }}
                  />
                  <span
                    className={`font-mono text-xs ${
                      indice === gastosPorMes.length - 1
                        ? "text-foreground"
                        : "text-muted-foreground"
                    }`}
                  >
                    {meses[indice]}
                  </span>
                </div>
              ))}
            </div>
          </article>

          <section className="space-y-3">
            <div className="flex items-center justify-between gap-4">
              <h2 className="text-xl font-semibold tracking-tight">
                Ultimas transacoes
              </h2>
              <Link href="/transacoes" className="text-sm font-semibold text-primary">
                Ver historico
              </Link>
            </div>
            <ListaTransacoes transacoes={ultimasTransacoes} />
          </section>
        </section>

        {exibirAvisoDemo ? (
          <section className="rounded-xl border border-primary/30 bg-primary/5 p-5">
            <div className="grid gap-4 md:grid-cols-[1fr_auto] md:items-center">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-primary">
                  Proximo sinal operacional
                </p>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  Ambiente demo - dados de exemplo.
                </p>
              </div>
              <span className="rounded-md border border-border px-3 py-2 font-mono text-xs text-muted-foreground">
                Fase 5
              </span>
            </div>
          </section>
        ) : null}
      </div>
    </AppShell>
  );
}
