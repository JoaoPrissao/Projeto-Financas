import { NextResponse } from "next/server";
import {
  NOME_COOKIE_SESSAO,
  obterSessaoAtual,
  opcoesCookieSessao,
} from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";

function limparCookieSessao(resposta: NextResponse) {
  resposta.cookies.set(NOME_COOKIE_SESSAO, "", {
    ...opcoesCookieSessao(),
    maxAge: 0,
  });
  return resposta;
}

async function revogarRefresh() {
  try {
    const sessao = await obterSessaoAtual();
    if (sessao?.refresh_token) {
      await fonteDados.logout(sessao.refresh_token);
    }
  } catch {
    // O logout do cliente não pode falhar: se o backend não responder, o
    // cookie é apagado do mesmo jeito e o refresh expira sozinho em até 7 dias.
  }
}

export async function GET(request: Request) {
  await revogarRefresh();
  return limparCookieSessao(
    NextResponse.redirect(new URL("/login?sessao=expirada", request.url)),
  );
}

export async function POST() {
  await revogarRefresh();
  const resposta = NextResponse.json({ ok: true });
  return limparCookieSessao(resposta);
}
