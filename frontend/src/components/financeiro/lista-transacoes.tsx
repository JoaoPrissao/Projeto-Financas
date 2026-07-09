import { formatarData, formatarMoeda } from "@/lib/formatacao";
import type { Transacao } from "@/types/financeiro";

export function ListaTransacoes({ transacoes }: { transacoes: Transacao[] }) {
  if (transacoes.length === 0) {
    return (
      <div className="rounded-xl border border-border bg-card p-6 text-sm text-muted-foreground">
        Nenhuma transacao encontrada.
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-card">
      <div className="divide-y divide-border">
        {transacoes.map((transacao) => (
          <div
            key={transacao.id}
            className="grid gap-3 px-5 py-4 transition-colors hover:bg-secondary/60 sm:grid-cols-[1fr_auto] sm:items-center"
          >
            <div>
              <p className="font-semibold">{transacao.descricao}</p>
              <p className="text-sm text-muted-foreground">
                {transacao.categoria} - {transacao.conta} -{" "}
                {formatarData(transacao.data)}
              </p>
            </div>
            <strong
              className={
                transacao.tipo === "receita"
                  ? "font-mono font-semibold text-[#63B584]"
                  : "font-mono font-semibold text-[#DE7160]"
              }
            >
              {transacao.tipo === "receita" ? "+" : "-"}
              {formatarMoeda(transacao.valor)}
            </strong>
          </div>
        ))}
      </div>
    </div>
  );
}
