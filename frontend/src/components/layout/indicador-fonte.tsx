import { modoFonteDados } from "@/lib/fontes-dados/modo";
import type { ModoFonteDados } from "@/lib/fontes-dados/tipos";

type IndicadorFonteProps = {
  modo?: ModoFonteDados;
};

// A etiqueta mostra de onde vêm os dados e serve só a quem desenvolve:
// fora do ambiente de desenvolvimento, quem usa o produto não a vê.
export function IndicadorFonte({ modo }: IndicadorFonteProps) {
  if (process.env.NODE_ENV !== "development") {
    return null;
  }

  const modoResolvido = modo ?? modoFonteDados();
  const label = modoResolvido === "api" ? "api" : "demo";

  return (
    <span className="rounded-md border border-border px-2 py-1 font-mono text-xs text-muted-foreground">
      {label}
    </span>
  );
}
