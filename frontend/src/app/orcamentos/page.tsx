import { CalendarClock, ShieldCheck, TriangleAlert } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { IndicadorFonte } from "@/components/layout/indicador-fonte";
import { FormularioOrcamento } from "@/components/financeiro/formulario-orcamento";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterDadosOrcamentos } from "@/lib/api/financeiro";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";
import { formatarMoeda } from "@/lib/formatacao";
import type { StatusOrcamento } from "@/types/financeiro";

const estilosStatus: Record<
  StatusOrcamento,
  { label: string; barra: string; card: string; icon: typeof ShieldCheck }
> = {
  ok: {
    label: "OK",
    barra: "bg-[#63B584]",
    card: "border-[#63B584]/35 bg-[#63B584]/5",
    icon: ShieldCheck,
  },
  alerta: {
    label: "Alerta",
    barra: "bg-primary",
    card: "border-primary/35 bg-primary/5",
    icon: CalendarClock,
  },
  estourado: {
    label: "Estourado",
    barra: "bg-[#DE7160]",
    card: "border-[#DE7160]/35 bg-[#DE7160]/5",
    icon: TriangleAlert,
  },
};

export default async function OrcamentosPage() {
  const sessao = await obterSessaoAtual();
  const [dados, categorias] = await comAuthOuLogin(() =>
    Promise.all([
      obterDadosOrcamentos({ accessToken: sessao?.access_token }),
      fonteDados.listarCategorias(sessao?.access_token),
    ]),
  );
  const { orcamentos, limiteTotal, usadoTotal, disponivelTotal, percentualTotal } =
    dados;
  const categoriasDespesa = categorias.filter((categoria) => categoria.tipo === "despesa");
  const vazio = orcamentos.length === 0;

  return (
    <AppShell ativo="orcamentos">
      <div className="space-y-8">
        <section className="grid gap-4 lg:grid-cols-[1fr_auto] lg:items-end">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
              Orçamentos
            </p>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight">
              Limites do mês
            </h1>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <IndicadorFonte />
            <div className="rounded-xl border border-border bg-card px-4 py-3">
              <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
                Disponível
              </p>
              <p className="mt-1 font-mono text-xl font-medium">
                {formatarMoeda(disponivelTotal)}
              </p>
            </div>
          </div>
        </section>

        <section className="grid gap-4 md:grid-cols-3">
          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Limite total
            </p>
            <p className="mt-4 font-mono text-2xl font-medium">
              {formatarMoeda(limiteTotal)}
            </p>
            <p className="mt-2 text-sm text-muted-foreground">Soma dos envelopes</p>
          </article>
          <article className="rounded-xl border border-border bg-card p-5">
            <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
              Usado
            </p>
            <p className="mt-4 font-mono text-2xl font-medium">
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
              Alerta a partir de 80% e estourado acima de 100% do limite.
            </p>
          </article>
        </section>

        <section className="grid gap-4 xl:grid-cols-[1fr_360px]">
          <div className="grid min-w-0 gap-4">
            {vazio ? (
              <article className="rounded-xl border border-dashed border-border bg-card p-8 text-center">
                <p className="text-lg font-semibold">Nenhum orçamento ainda</p>
                <p className="mt-2 text-sm text-muted-foreground">
                  Defina um teto de gasto por categoria no formulário ao lado para
                  começar a acompanhar seus limites do mês.
                </p>
              </article>
            ) : (
              orcamentos.map((orcamento) => {
                const percentual = Math.round(orcamento.percentual);
                const estilo = estilosStatus[orcamento.status];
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

                    <div className="mt-4 grid gap-3 text-sm text-muted-foreground sm:grid-cols-2">
                      <span>
                        Uso:{" "}
                        <strong className="font-mono font-medium text-foreground">
                          {percentual}%
                        </strong>
                      </span>
                      <span>
                        Livre:{" "}
                        <strong className="font-mono font-medium text-foreground">
                          {formatarMoeda(orcamento.disponivel)}
                        </strong>
                      </span>
                    </div>
                  </article>
                );
              })
            )}
          </div>

          <aside className="space-y-4">
            <FormularioOrcamento categorias={categoriasDespesa} />

            {vazio ? null : (
              <article className="rounded-xl border border-border bg-card p-5">
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
                  Distribuição
                </p>
                <div className="mt-5 space-y-3">
                  {orcamentos.map((orcamento) => {
                    const peso =
                      limiteTotal > 0
                        ? Math.round((orcamento.limite / limiteTotal) * 100)
                        : 0;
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
            )}
          </aside>
        </section>
      </div>
    </AppShell>
  );
}
