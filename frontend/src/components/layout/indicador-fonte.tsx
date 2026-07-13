import { modoFonteDados } from "@/lib/fontes-dados/modo";
import type { ModoFonteDados } from "@/lib/fontes-dados/tipos";

type IndicadorFonteProps = {
  modo?: ModoFonteDados;
};

export function IndicadorFonte({ modo }: IndicadorFonteProps) {
  const modoResolvido = modo ?? modoFonteDados();
  const label = modoResolvido === "api" ? "api" : "demo";

  return (
    <span className="rounded-md border border-border px-2 py-1 font-mono text-xs text-muted-foreground">
      {label}
    </span>
  );
}
