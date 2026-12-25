"use client";

import { useState } from "react";
import { LogOut } from "lucide-react";

type VarianteBotaoSair = "lateral" | "cabecalho";

type BotaoSairProps = {
  onSaiu?: () => void;
  variante?: VarianteBotaoSair;
};

const CLASSES_POR_VARIANTE: Record<VarianteBotaoSair, string> = {
  lateral:
    "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground disabled:opacity-60",
  cabecalho:
    "inline-flex shrink-0 items-center gap-2 rounded-lg border border-border bg-card px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground disabled:opacity-60",
};

export function BotaoSair({ onSaiu, variante = "lateral" }: BotaoSairProps) {
  const [saindo, setSaindo] = useState(false);

  async function sair() {
    setSaindo(true);
    try {
      await fetch("/api/auth/logout", { method: "POST" });
    } finally {
      if (onSaiu) {
        onSaiu();
      } else {
        window.location.assign("/login");
      }
    }
  }

  return (
    <button
      type="button"
      onClick={sair}
      disabled={saindo}
      className={CLASSES_POR_VARIANTE[variante]}
    >
      <LogOut className="h-4 w-4" />
      {saindo ? "Saindo..." : "Sair"}
    </button>
  );
}
