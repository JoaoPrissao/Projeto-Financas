import { formatarData, formatarMoeda } from "@/lib/formatacao";
import type { Transacao } from "@/types/financeiro";

function obterClasseValor(transacao: Transacao): string {
  if (transacao.tipo === "receita") {
    return "text-emerald-700";
  }

  if (transacao.tipo === "despesa") {
    return "text-red-700";
  }

  return "text-foreground";
}

function obterSinalValor(transacao: Transacao): string {
  if (transacao.tipo === "receita") {
    return "+";
  }

  if (transacao.tipo === "despesa") {
    return "-";
  }

  return "";
}

export function ListaTransacoes({ transacoes }: { transacoes: Transacao[] }) {
  if (transacoes.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-card p-6 text-sm text-muted-foreground">
        Nenhuma transacao encontrada.
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-card">
      <div className="divide-y divide-border">
        {transacoes.map((transacao) => (
          <div
            key={transacao.id}
            className="grid gap-2 px-4 py-3 sm:grid-cols-[1fr_auto] sm:items-center"
          >
            <div>
              <p className="font-medium">{transacao.descricao}</p>
              <p className="text-sm text-muted-foreground">
                {transacao.categoria ?? "Sem categoria"} - {transacao.conta} -{" "}
                {formatarData(transacao.data)}
              </p>
            </div>
            <strong className={obterClasseValor(transacao)}>
              {obterSinalValor(transacao)}
              {formatarMoeda(transacao.valor)}
            </strong>
          </div>
        ))}
      </div>
    </div>
  );
}
