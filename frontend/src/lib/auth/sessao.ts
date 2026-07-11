import { cookies } from "next/headers";
import type { AuthTokens } from "@/types/financeiro";

export const NOME_COOKIE_SESSAO = "financas.sessao";

// Provisorio na fase mock (sem refresh automatico). A3 troca por access curto + refresh.
export const MAX_AGE_SESSAO = 60 * 60 * 8; // 8 horas, em segundos

export type ConteudoSessao = Pick<AuthTokens, "access_token" | "refresh_token">;

export function opcoesCookieSessao() {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    path: "/",
    secure: process.env.NODE_ENV === "production",
    maxAge: MAX_AGE_SESSAO,
  };
}

export async function obterSessaoAtual(): Promise<ConteudoSessao | null> {
  const armazenamento = await cookies();
  const bruto = armazenamento.get(NOME_COOKIE_SESSAO)?.value;
  if (!bruto) {
    return null;
  }
  try {
    return JSON.parse(bruto) as ConteudoSessao;
  } catch {
    return null;
  }
}
