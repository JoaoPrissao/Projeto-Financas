import { EstadoTela } from "@/components/ui/estado-tela";
import { formatarData, formatarMoeda } from "@/lib/formatacao";
import type { Transacao } from "@/types/financeiro";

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
        titulo={vazio?.titulo ?? "Nenhuma transacao encontrada"}
        descricao={
          vazio?.descricao ??
          "Quando houver lancamentos no periodo, eles aparecem aqui."
        }
        acao={{ href: "/transacoes/nova", label: "Nova transacao" }}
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
