import { NextResponse } from "next/server";
import { NOME_COOKIE_SESSAO, opcoesCookieSessao } from "@/lib/auth/sessao";

export async function POST() {
  const resposta = NextResponse.json({ ok: true });
  resposta.cookies.set(NOME_COOKIE_SESSAO, "", {
    ...opcoesCookieSessao(),
    maxAge: 0,
  });
  return resposta;
}
