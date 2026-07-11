import Link from "next/link";
import { CartaoKpi } from "@/components/financeiro/cartao-kpi";
import { ListaTransacoes } from "@/components/financeiro/lista-transacoes";
import { AppShell } from "@/components/layout/app-shell";
import { fonteDados } from "@/lib/fontes-dados";
import { calcularResumo, formatarMoeda } from "@/lib/formatacao";

export default async function DashboardPage() {
  const transacoes = await fonteDados.listarTransacoes({ limit: 200 });
  const resumo = calcularResumo(transacoes);
  const ultimasTransacoes = transacoes.slice(0, 4);

  return (
    <AppShell>
      <div className="space-y-8">
        <section className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-sm text-muted-foreground">Visao geral</p>
            <h1 className="mt-2 text-3xl font-semibold tracking-normal">
              Dashboard financeiro
            </h1>
          </div>
          <Link
            href="/transacoes/nova"
            className="inline-flex rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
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
            descricao="Transacoes no mock"
            tom="neutro"
          />
        </section>

        <section className="space-y-3">
          <div className="flex items-center justify-between gap-4">
            <h2 className="text-xl font-semibold tracking-normal">
              Ultimas transacoes
            </h2>
            <Link href="/transacoes" className="text-sm font-medium text-primary">
              Ver historico
            </Link>
          </div>
          <ListaTransacoes transacoes={ultimasTransacoes} />
        </section>
      </div>
    </AppShell>
  );
}
