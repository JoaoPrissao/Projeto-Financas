import Link from "next/link";
import { AlertTriangle, Inbox, LoaderCircle } from "lucide-react";
import { cn } from "@/lib/utils";

type AcaoEstadoTela = {
  label: string;
  href?: string;
  onClick?: () => void;
};

type EstadoTelaProps = {
  titulo: string;
  descricao: string;
  variante?: "vazio" | "erro" | "loading";
  acao?: AcaoEstadoTela;
  className?: string;
};

const estilos = {
  vazio: {
    borda: "border-border bg-card",
    icone: "border-border bg-secondary text-muted-foreground",
    Icone: Inbox,
  },
  erro: {
    borda: "border-[#DE7160]/35 bg-[#DE7160]/5",
    icone: "border-[#DE7160]/35 bg-[#DE7160]/10 text-[#DE7160]",
    Icone: AlertTriangle,
  },
  loading: {
    borda: "border-primary/30 bg-primary/5",
    icone: "border-primary/35 bg-primary/10 text-primary",
    Icone: LoaderCircle,
  },
};

export function EstadoTela({
  titulo,
  descricao,
  variante = "vazio",
  acao,
  className,
}: EstadoTelaProps) {
  const estilo = estilos[variante];
  const Icone = estilo.Icone;

  return (
    <section
      className={cn(
        "grid gap-4 rounded-xl border p-5 sm:grid-cols-[auto_1fr] sm:items-start",
        estilo.borda,
        className,
      )}
      role={variante === "loading" ? "status" : undefined}
      aria-live={variante === "loading" ? "polite" : undefined}
    >
      <div
        className={cn(
          "flex h-11 w-11 items-center justify-center rounded-lg border",
          estilo.icone,
        )}
      >
        <Icone
          className={cn("h-5 w-5", variante === "loading" && "animate-spin")}
          aria-hidden="true"
        />
      </div>
      <div className="min-w-0">
        <h2 className="text-base font-semibold tracking-tight text-foreground">
          {titulo}
        </h2>
        <p className="mt-2 max-w-xl text-sm leading-6 text-muted-foreground">
          {descricao}
        </p>
        {acao ? <AcaoEstadoTela acao={acao} /> : null}
      </div>
    </section>
  );
}

function AcaoEstadoTela({ acao }: { acao: AcaoEstadoTela }) {
  const className =
    "mt-4 inline-flex rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background";

  if (acao.href) {
    return (
      <Link href={acao.href} className={className}>
        {acao.label}
      </Link>
    );
  }

  return (
    <button type="button" onClick={acao.onClick} className={className}>
      {acao.label}
    </button>
  );
}
