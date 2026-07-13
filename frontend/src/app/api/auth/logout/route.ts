import { NextResponse } from "next/server";
import { NOME_COOKIE_SESSAO, opcoesCookieSessao } from "@/lib/auth/sessao";

function limparCookieSessao(resposta: NextResponse) {
  resposta.cookies.set(NOME_COOKIE_SESSAO, "", {
    ...opcoesCookieSessao(),
    maxAge: 0,
  });
  return resposta;
}

export async function GET(request: Request) {
  return limparCookieSessao(
    NextResponse.redirect(new URL("/login?sessao=expirada", request.url)),
  );
}

export async function POST() {
  const resposta = NextResponse.json({ ok: true });
  return limparCookieSessao(resposta);
}
