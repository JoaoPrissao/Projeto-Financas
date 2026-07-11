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
