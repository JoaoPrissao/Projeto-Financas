import { EstadoTela } from "@/components/ui/estado-tela";
import { formatarData, formatarMoeda } from "@/lib/formatacao";
import type { Transacao } from "@/types/financeiro";

function obterClasseValor(transacao: Transacao): string {
  if (transacao.tipo === "receita") {
    return "font-mono font-semibold text-[#63B584]";
  }

  if (transacao.tipo === "despesa") {
    return "font-mono font-semibold text-[#DE7160]";
  }

  return "font-mono font-semibold text-foreground";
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

type ListaTransacoesProps = {
  transacoes: Transacao[];
  vazio?: {
    titulo: string;
    descricao: string;
  };
};

export function ListaTransacoes({ transacoes, vazio }: ListaTransacoesProps) {
  if (transacoes.length === 0) {
    return (
      <EstadoTela
        titulo={vazio?.titulo ?? "Nenhuma transação encontrada"}
        descricao={
          vazio?.descricao ??
          "Quando houver lançamentos no período, eles aparecem aqui."
        }
        acao={{ href: "/transacoes/nova", label: "Nova transação" }}
      />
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
            <div className="min-w-0 break-words">
              <p className="font-semibold">{transacao.descricao}</p>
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
