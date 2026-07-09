type TomKpi = "neutro" | "positivo" | "negativo";

type CartaoKpiProps = {
  titulo: string;
  valor: string;
  descricao: string;
  tom?: TomKpi;
};

const tons: Record<TomKpi, string> = {
  neutro: "border-border",
  positivo: "border-emerald-500",
  negativo: "border-red-500",
};

export function CartaoKpi({
  titulo,
  valor,
  descricao,
  tom = "neutro",
}: CartaoKpiProps) {
  return (
    <article className={`rounded-lg border-l-4 bg-card p-4 shadow-sm ${tons[tom]}`}>
      <p className="text-sm text-muted-foreground">{titulo}</p>
      <strong className="mt-3 block text-2xl font-semibold tracking-normal">
        {valor}
      </strong>
      <p className="mt-2 text-sm text-muted-foreground">{descricao}</p>
    </article>
  );
}
