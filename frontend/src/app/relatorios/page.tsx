import Link from "next/link";
import { AppShell } from "@/components/layout/app-shell";
import { IndicadorFonte } from "@/components/layout/indicador-fonte";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterDadosRelatorios } from "@/lib/api/financeiro";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { formatarMoeda } from "@/lib/formatacao";
import type { GranularidadeRelatorio } from "@/types/financeiro";

const tonsInsight = {
  ambar: "border-primary/35 bg-primary/5 text-primary",
  positivo: "border-[#63B584]/35 bg-[#63B584]/5 text-[#63B584]",
  negativo: "border-[#DE7160]/35 bg-[#DE7160]/5 text-[#DE7160]",
};

const nomesMes = [
  "jan",
  "fev",
  "mar",
  "abr",
  "mai",
  "jun",
  "jul",
  "ago",
  "set",
  "out",
  "nov",
  "dez",
];

const periodos: { valor: GranularidadeRelatorio; rotulo: string }[] = [
  { valor: "mes", rotulo: "Mês" },
  { valor: "trimestre", rotulo: "Trimestre" },
  { valor: "ano", rotulo: "Ano" },
];

type RelatoriosPageProps = {
  searchParams?: Promise<{ granularidade?: string }>;
};

function normalizarGranularidade(valor?: string): GranularidadeRelatorio {
  return valor === "trimestre" || valor === "ano" ? valor : "mes";
}

export default async function RelatoriosPage({
  searchParams,
}: RelatoriosPageProps = {}) {
  const parametros = await searchParams;
  const granularidade = normalizarGranularidade(parametros?.granularidade);
  const sessao = await obterSessaoAtual();
  const {
    evolucaoMensal,
    gastosPorCategoria,
    insightsFinanceiros,
    totalDespesas,
    resultadoAtual,
    maiorValorMensal,
  } = await comAuthOuLogin(() =>
    obterDadosRelatorios({ granularidade, accessToken: sessao?.access_token }),
  );
  const mesAtual = evolucaoMensal.at(-1);
  const rotuloMesAtual = mesAtual ? nomesMes[mesAtual.mes - 1] : "";

  return (
    <AppShell ativo="relatorios">
      <div className="space-y-8">
        <section className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
              Relatórios
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">
              Leitura financeira
            </h1>
          </div>
          <IndicadorFonte />
        </section>

        <section className="grid gap-4 lg:grid-cols-[1.4fr_0.9fr]">
          <article
            data-testid="quadro-evolucao"
            className="min-w-0 overflow-hidden rounded-xl border border-border bg-card p-5"
          >
            <div className="flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
                  Evolução mensal
                </p>
                <p className="mt-2 font-mono text-2xl font-medium tracking-[-0.02em]">
                  {formatarMoeda(resultadoAtual)}
                </p>
              </div>
              {rotuloMesAtual ? (
                <span className="rounded-md border border-primary/30 bg-primary/5 px-3 py-1.5 text-xs font-bold uppercase tracking-[0.12em] text-primary">
                  {rotuloMesAtual.toUpperCase()}
                </span>
              ) : null}
            </div>

            <div
              data-testid="grafico-evolucao"
              className="mt-8 flex h-72 min-w-0 items-end gap-1 sm:gap-4"
            >
              {evolucaoMensal.map((item) => (
                <div
                  key={`${item.ano}-${item.mes}`}
                  className="flex h-full min-w-0 flex-1 flex-col justify-end gap-2"
                >
                  <div className="flex h-full min-w-0 items-end gap-0.5 sm:gap-1.5">
                    <div
                      className="w-full rounded-t-sm bg-[#63B584]"
                      style={{
                        height: `${(item.receitas / maiorValorMensal) * 100}%`,
                      }}
                      title={`Receitas ${formatarMoeda(item.receitas)}`}
                    />
                    <div
                      className="w-full rounded-t-sm bg-[#DE7160]"
                      style={{
                        height: `${(item.despesas / maiorValorMensal) * 100}%`,
                      }}
                      title={`Despesas ${formatarMoeda(item.despesas)}`}
                    />
                  </div>
                  <span className="truncate text-center font-mono text-[10px] text-muted-foreground sm:text-xs">
                    {nomesMes[item.mes - 1]}
                  </span>
                </div>
              ))}
            </div>

            <div className="mt-5 flex flex-wrap gap-3 text-sm text-muted-foreground">
              <span className="inline-flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-[#63B584]" />
                Receitas
              </span>
              <span className="inline-flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-[#DE7160]" />
                Despesas
              </span>
            </div>
          </article>

          <article
            data-testid="quadro-categorias"
            className="min-w-0 rounded-xl border border-border bg-card p-5"
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0">
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
                  Gastos por categoria
                </p>
                <p className="mt-2 font-mono text-2xl font-medium tracking-[-0.02em]">
                  {formatarMoeda(totalDespesas)}
                </p>
              </div>
              <div className="inline-flex max-w-full shrink-0 rounded-lg border border-border bg-card p-1">
                {periodos.map((periodo) => (
                  <Link
                    key={periodo.valor}
                    href={`/relatorios?granularidade=${periodo.valor}`}
                    className={`rounded-md px-3 py-1.5 text-sm font-semibold ${
                      granularidade === periodo.valor
                        ? "bg-secondary text-foreground"
                        : "text-muted-foreground"
                    }`}
                  >
                    {periodo.rotulo}
                  </Link>
                ))}
              </div>
            </div>
            <div className="mt-6 space-y-5">
              {gastosPorCategoria.length > 0 ? (
                gastosPorCategoria.map((item) => (
                  <div key={item.categoria}>
                    <div className="flex items-center justify-between gap-3 text-sm">
                      <span className="min-w-0 truncate font-semibold">
                        {item.categoria}
                      </span>
                      <span className="font-mono text-muted-foreground">
                        {formatarMoeda(item.valor)}
                      </span>
                    </div>
                    <div className="mt-2 h-2 rounded-full bg-[#26282D]">
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${item.percentual}%`,
                          backgroundColor: item.cor,
                        }}
                      />
                    </div>
                  </div>
                ))
              ) : (
                <p className="text-sm text-muted-foreground">
                  Sem gastos no período.
                </p>
              )}
            </div>
          </article>
        </section>

        <section>
          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Leituras do mês
            </p>
            {insightsFinanceiros.length > 0 ? (
              <div className="mt-5 grid gap-3">
                {insightsFinanceiros.map((insight) => (
                  <div
                    key={insight.titulo}
                    className={`rounded-xl border p-4 ${tonsInsight[insight.tom]}`}
                  >
                    <p className="font-semibold text-foreground">
                      {insight.titulo}
                    </p>
                    <p className="mt-2 text-sm leading-6 text-muted-foreground">
                      {insight.descricao}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-5 text-sm text-muted-foreground">
                Sem leituras para o mês ainda. Registre transações para ver
                análises aqui.
              </p>
            )}
          </article>
        </section>
      </div>
    </AppShell>
  );
}
