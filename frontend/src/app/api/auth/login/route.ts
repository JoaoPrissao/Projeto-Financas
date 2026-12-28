import { NextResponse } from "next/server";
import { fonteDados } from "@/lib/fontes-dados";
import { ErroApi } from "@/lib/fontes-dados/api";
import {
  NOME_COOKIE_SESSAO,
  opcoesCookieSessao,
  type ConteudoSessao,
} from "@/lib/auth/sessao";

export async function POST(request: Request) {
  // Defesa contra CSRF de login: só JSON, que força o preflight em outro site.
  const tipo = request.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
  if (tipo !== "application/json") {
    return NextResponse.json({ erro: "Requisição inválida." }, { status: 415 });
  }

  let corpo: { email?: string; senha?: string };
  try {
    corpo = await request.json();
  } catch {
    return NextResponse.json({ erro: "Requisição inválida." }, { status: 400 });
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
      error instanceof Error ? error.message : "Não foi possível entrar.";
    // 429 do backend (limite de tentativas) chega como 429; o resto segue 401.
    const status = error instanceof ErroApi && error.status === 429 ? 429 : 401;
    return NextResponse.json({ erro: mensagem }, { status });
  }
}
