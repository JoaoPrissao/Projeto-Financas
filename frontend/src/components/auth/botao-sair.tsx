"use client";

import { useState } from "react";
import { LogOut } from "lucide-react";

type BotaoSairProps = {
  onSaiu?: () => void;
};

export function BotaoSair({ onSaiu }: BotaoSairProps) {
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
      className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground disabled:opacity-60"
    >
      <LogOut className="h-4 w-4" />
      {saindo ? "Saindo..." : "Sair"}
    </button>
  );
}
