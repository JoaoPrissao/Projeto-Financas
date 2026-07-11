import { NextResponse } from "next/server";
import { fonteDados } from "@/lib/fontes-dados";
import {
  NOME_COOKIE_SESSAO,
  opcoesCookieSessao,
  type ConteudoSessao,
} from "@/lib/auth/sessao";

export async function POST(request: Request) {
  let corpo: { email?: string; senha?: string };
  try {
    corpo = await request.json();
  } catch {
    return NextResponse.json({ erro: "Requisicao invalida." }, { status: 400 });
  }

  const { email, senha } = corpo;
  if (!email || !senha) {
    return NextResponse.json(
      { erro: "Informe email e senha." },
      { status: 400 },
    );
  }

  try {
    const sessao = await fonteDados.login({ email, senha });
    const conteudo: ConteudoSessao = {
      access_token: sessao.tokens.access_token,
      refresh_token: sessao.tokens.refresh_token,
    };
    const resposta = NextResponse.json({ ok: true });
    resposta.cookies.set(
      NOME_COOKIE_SESSAO,
      JSON.stringify(conteudo),
      opcoesCookieSessao(),
    );
    return resposta;
  } catch (error) {
    const mensagem =
      error instanceof Error ? error.message : "Nao foi possivel entrar.";
    return NextResponse.json({ erro: mensagem }, { status: 401 });
  }
}
