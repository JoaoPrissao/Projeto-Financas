import { CalendarClock, ShieldCheck, TriangleAlert } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { formatarData, formatarMoeda } from "@/lib/formatacao";
import {
  calcularDisponivelOrcamento,
  calcularPercentualOrcamento,
  obterStatusOrcamento,
  orcamentosDetalhadosMock,
  type StatusOrcamento,
} from "@/lib/orcamentos-mock";

const estilosStatus: Record<
  StatusOrcamento,
  { label: string; barra: string; card: string; icon: typeof ShieldCheck }
> = {
  saudavel: {
    label: "Saudavel",
    barra: "bg-[#63B584]",
    card: "border-[#63B584]/35 bg-[#63B584]/5",
    icon: ShieldCheck,
  },
  atencao: {
    label: "Atencao",
    barra: "bg-primary",
    card: "border-primary/35 bg-primary/5",
    icon: CalendarClock,
  },
  critico: {
    label: "Critico",
    barra: "bg-[#DE7160]",
    card: "border-[#DE7160]/35 bg-[#DE7160]/5",
    icon: TriangleAlert,
  },
};

export default function OrcamentosPage() {
  const limiteTotal = orcamentosDetalhadosMock.reduce(
    (total, orcamento) => total + orcamento.limite,
    0,
  );
  const usadoTotal = orcamentosDetalhadosMock.reduce(
    (total, orcamento) => total + orcamento.usado,
    0,
  );
  const disponivelTotal = Math.max(limiteTotal - usadoTotal, 0);
  const percentualTotal = Math.round((usadoTotal / limiteTotal) * 100);

  return (
    <AppShell ativo="orcamentos">
      <div className="space-y-8">
        <section className="grid gap-4 lg:grid-cols-[1fr_auto] lg:items-end">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
              Orcamentos
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">
              Limites do mes
            </h1>
          </div>
          <div className="rounded-xl border border-border bg-card px-4 py-3">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Disponivel
            </p>
            <p className="mt-1 font-mono text-xl font-medium">
              {formatarMoeda(disponivelTotal)}
            </p>
          </div>
        </section>

        <section className="grid gap-4 md:grid-cols-3">
          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Limite total
            </p>
            <p className="mt-4 font-mono text-2xl font-medium tracking-[-0.02em]">
              {formatarMoeda(limiteTotal)}
            </p>
            <p className="mt-2 text-sm text-muted-foreground">Soma dos envelopes</p>
          </article>
          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Usado
            </p>
            <p className="mt-4 font-mono text-2xl font-medium tracking-[-0.02em]">
              {formatarMoeda(usadoTotal)}
            </p>
            <p className="mt-2 text-sm text-muted-foreground">
              {percentualTotal}% do limite mensal
            </p>
          </article>
          <article className="rounded-xl border border-primary/30 bg-primary/5 p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-primary">
              Regra operacional
            </p>
            <p className="mt-4 text-sm leading-6 text-muted-foreground">
              Alertar acima de 75% e tratar como critico a partir de 90% do
              limite.
            </p>
          </article>
        </section>

        <section className="grid gap-4 xl:grid-cols-[1fr_360px]">
          <div className="grid gap-4">
            {orcamentosDetalhadosMock.map((orcamento) => {
              const percentual = calcularPercentualOrcamento(orcamento);
              const disponivel = calcularDisponivelOrcamento(orcamento);
              const status = obterStatusOrcamento(percentual);
              const estilo = estilosStatus[status];
              const Icone = estilo.icon;

              return (
                <article
                  key={orcamento.id}
                  className="rounded-xl border border-border bg-card p-5"
                >
                  <div className="grid gap-4 lg:grid-cols-[1fr_auto] lg:items-start">
                    <div>
                      <div className="flex flex-wrap items-center gap-3">
                        <h2 className="text-xl font-semibold tracking-tight">
                          {orcamento.nome}
                        </h2>
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-bold uppercase tracking-[0.1em] ${estilo.card}`}
                        >
                          <Icone className="h-3.5 w-3.5" />
                          {estilo.label}
                        </span>
                      </div>
                      <p className="mt-2 text-sm text-muted-foreground">
                        {orcamento.categoria}
                      </p>
                    </div>
                    <div className="text-left lg:text-right">
                      <p className="font-mono text-xl font-medium">
                        {formatarMoeda(orcamento.usado)}
                      </p>
                      <p className="text-sm text-muted-foreground">
                        de {formatarMoeda(orcamento.limite)}
                      </p>
                    </div>
                  </div>

                  <div className="mt-5 h-2 rounded-full bg-[#26282D]">
                    <div
                      className={`h-full rounded-full ${estilo.barra}`}
                      style={{ width: `${Math.min(percentual, 100)}%` }}
                    />
                  </div>

                  <div className="mt-4 grid gap-3 text-sm text-muted-foreground sm:grid-cols-3">
                    <span>
                      Uso:{" "}
                      <strong className="font-mono font-medium text-foreground">
                        {percentual}%
                      </strong>
                    </span>
                    <span>
                      Livre:{" "}
                      <strong className="font-mono font-medium text-foreground">
                        {formatarMoeda(disponivel)}
                      </strong>
                    </span>
                    <span>
                      Revisao:{" "}
                      <strong className="font-medium text-foreground">
                        {formatarData(orcamento.proximaRevisao)}
                      </strong>
                    </span>
                  </div>
                </article>
              );
            })}
          </div>

          <aside className="space-y-4">
            <article className="rounded-xl border border-border bg-card p-5">
              <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
                Distribuicao
              </p>
              <div className="mt-5 space-y-3">
                {orcamentosDetalhadosMock.map((orcamento) => {
                  const peso = Math.round((orcamento.limite / limiteTotal) * 100);
                  return (
                    <div key={orcamento.id}>
                      <div className="flex justify-between gap-3 text-sm">
                        <span className="font-semibold">{orcamento.nome}</span>
                        <span className="font-mono text-muted-foreground">
                          {peso}%
                        </span>
                      </div>
                      <div className="mt-2 h-2 rounded-full bg-[#26282D]">
                        <div
                          className="h-full rounded-full bg-primary"
                          style={{ width: `${peso}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </article>

            <article className="rounded-xl border border-primary/30 bg-primary/5 p-5">
              <p className="text-xs font-bold uppercase tracking-[0.12em] text-primary">
                Proximo backend
              </p>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">
                Esta tela ja separa os dados em mock proprio para virar resposta
                de API quando budgets estiverem prontos.
              </p>
            </article>
          </aside>
        </section>
      </div>
    </AppShell>
  );
}
