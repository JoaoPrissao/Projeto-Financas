type TomKpi = "neutro" | "positivo" | "negativo";

type CartaoKpiProps = {
  titulo: string;
  valor: string;
  descricao: string;
  tom?: TomKpi;
};

const tons: Record<TomKpi, string> = {
  neutro: "border-l-border",
  positivo: "border-l-[#63B584]",
  negativo: "border-l-[#DE7160]",
};

export function CartaoKpi({
  titulo,
  valor,
  descricao,
  tom = "neutro",
}: CartaoKpiProps) {
  return (
    <article
      className={`rounded-xl border border-border border-l-4 bg-card p-5 ${tons[tom]}`}
    >
      <p className="text-xs font-bold uppercase tracking-[0.12em] text-muted-foreground">
        {titulo}
      </p>
      <strong className="mt-4 block font-mono text-2xl font-medium tracking-[-0.02em]">
        {valor}
      </strong>
      <p className="mt-2 text-sm text-muted-foreground">{descricao}</p>
    </article>
  );
}
