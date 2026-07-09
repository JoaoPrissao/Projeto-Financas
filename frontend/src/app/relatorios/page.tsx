import { AppShell } from "@/components/layout/app-shell";
import { formatarMoeda } from "@/lib/formatacao";
import {
  evolucaoMensalMock,
  gastosPorCategoriaMock,
  insightsFinanceirosMock,
  orcamentosMock,
} from "@/lib/relatorios-mock";

const maiorValorMensal = Math.max(
  ...evolucaoMensalMock.flatMap((item) => [item.receitas, item.despesas]),
);

const tonsInsight = {
  ambar: "border-primary/35 bg-primary/5 text-primary",
  positivo: "border-[#63B584]/35 bg-[#63B584]/5 text-[#63B584]",
  negativo: "border-[#DE7160]/35 bg-[#DE7160]/5 text-[#DE7160]",
};

export default function RelatoriosPage() {
  const totalDespesas = gastosPorCategoriaMock.reduce(
    (total, item) => total + item.valor,
    0,
  );
  const mesAtual = evolucaoMensalMock.at(-1);
  const resultadoAtual = mesAtual ? mesAtual.receitas - mesAtual.despesas : 0;

  return (
    <AppShell ativo="relatorios">
      <div className="space-y-8">
        <section className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
              Relatorios
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">
              Leitura financeira
            </h1>
          </div>
          <div className="inline-flex rounded-lg border border-border bg-card p-1">
            {["Mes", "Trimestre", "Ano"].map((periodo, indice) => (
              <span
                key={periodo}
                className={`rounded-md px-3 py-1.5 text-sm font-semibold ${
                  indice === 0
                    ? "bg-secondary text-foreground"
                    : "text-muted-foreground"
                }`}
              >
                {periodo}
              </span>
            ))}
          </div>
        </section>

        <section className="grid gap-4 lg:grid-cols-[1.4fr_0.9fr]">
          <article className="rounded-xl border border-border bg-card p-5">
            <div className="flex items-center justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
                  Evolucao mensal
                </p>
                <p className="mt-2 font-mono text-2xl font-medium tracking-[-0.02em]">
                  {formatarMoeda(resultadoAtual)}
                </p>
              </div>
              <span className="rounded-md border border-primary/30 bg-primary/5 px-3 py-1.5 text-xs font-bold uppercase tracking-[0.12em] text-primary">
                Jul
              </span>
            </div>

            <div className="mt-8 flex h-72 items-end gap-4">
              {evolucaoMensalMock.map((item) => (
                <div key={item.mes} className="flex h-full flex-1 flex-col justify-end gap-2">
                  <div className="flex h-full items-end gap-1.5">
                    <div
                      className="w-full rounded-t-sm bg-[#63B584]"
                      style={{ height: `${(item.receitas / maiorValorMensal) * 100}%` }}
                      title={`Receitas ${formatarMoeda(item.receitas)}`}
                    />
                    <div
                      className="w-full rounded-t-sm bg-[#DE7160]"
                      style={{ height: `${(item.despesas / maiorValorMensal) * 100}%` }}
                      title={`Despesas ${formatarMoeda(item.despesas)}`}
                    />
                  </div>
                  <span className="text-center font-mono text-xs text-muted-foreground">
                    {item.mes}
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

          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Gastos por categoria
            </p>
            <p className="mt-2 font-mono text-2xl font-medium tracking-[-0.02em]">
              {formatarMoeda(totalDespesas)}
            </p>
            <div className="mt-6 space-y-5">
              {gastosPorCategoriaMock.map((item) => (
                <div key={item.categoria}>
                  <div className="flex items-center justify-between gap-3 text-sm">
                    <span className="font-semibold">{item.categoria}</span>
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
              ))}
            </div>
          </article>
        </section>

        <section className="grid gap-4 lg:grid-cols-[0.9fr_1.1fr]">
          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Orcamentos mockados
            </p>
            <div className="mt-6 space-y-5">
              {orcamentosMock.map((orcamento) => {
                const percentual = Math.round((orcamento.usado / orcamento.limite) * 100);
                return (
                  <div key={orcamento.nome}>
                    <div className="flex items-center justify-between gap-3">
                      <span className="font-semibold">{orcamento.nome}</span>
                      <span className="font-mono text-sm text-muted-foreground">
                        {percentual}%
                      </span>
                    </div>
                    <div className="mt-2 h-2 rounded-full bg-[#26282D]">
                      <div
                        className="h-full rounded-full bg-primary"
                        style={{ width: `${Math.min(percentual, 100)}%` }}
                      />
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">
                      {formatarMoeda(orcamento.usado)} de{" "}
                      {formatarMoeda(orcamento.limite)}
                    </p>
                  </div>
                );
              })}
            </div>
          </article>

          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Leituras do mes
            </p>
            <div className="mt-5 grid gap-3">
              {insightsFinanceirosMock.map((insight) => (
                <div
                  key={insight.titulo}
                  className={`rounded-xl border p-4 ${tonsInsight[insight.tom]}`}
                >
                  <p className="font-semibold text-foreground">{insight.titulo}</p>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    {insight.descricao}
                  </p>
                </div>
              ))}
            </div>
          </article>
        </section>
      </div>
    </AppShell>
  );
}
