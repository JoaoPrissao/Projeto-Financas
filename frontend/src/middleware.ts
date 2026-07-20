import { NextResponse, type NextRequest } from "next/server";
import { fonteDadosApi } from "@/lib/fontes-dados/api";
import {
  NOME_COOKIE_SESSAO,
  opcoesCookieSessao,
  type ConteudoSessao,
} from "@/lib/auth/sessao";
import { precisaRenovar, verificarToken } from "@/lib/auth/jwt";

const BUFFER_EXPIRACAO_SEGUNDOS = 60;

type ResultadoSessao =
  | { valido: true; cookieRenovado: string | null }
  | { valido: false };

function ehModoApi(): boolean {
  return process.env.NEXT_PUBLIC_FONTE_DADOS === "api";
}

function limparCookieSessao(resposta: NextResponse): NextResponse {
  resposta.cookies.set(NOME_COOKIE_SESSAO, "", {
    ...opcoesCookieSessao(),
    maxAge: 0,
  });
  return resposta;
}

function respostaSeguindo(
  request: NextRequest,
  cookieRenovado: string | null,
): NextResponse {
  if (!cookieRenovado) {
    return NextResponse.next();
  }
  request.cookies.set(NOME_COOKIE_SESSAO, cookieRenovado);
  const resposta = NextResponse.next({ request });
  resposta.cookies.set(NOME_COOKIE_SESSAO, cookieRenovado, opcoesCookieSessao());
  return resposta;
}

function respostaRedirecionando(
  request: NextRequest,
  destino: string,
  cookieRenovado: string | null,
): NextResponse {
  const resposta = NextResponse.redirect(new URL(destino, request.url));
  if (cookieRenovado) {
    resposta.cookies.set(NOME_COOKIE_SESSAO, cookieRenovado, opcoesCookieSessao());
  }
  return resposta;
}

async function avaliarSessao(conteudo: ConteudoSessao): Promise<ResultadoSessao> {
  const payloadAcesso = await verificarToken(conteudo.access_token, "access");
  if (payloadAcesso && !precisaRenovar(payloadAcesso, BUFFER_EXPIRACAO_SEGUNDOS)) {
    return { valido: true, cookieRenovado: null };
  }

  const payloadRefresh = await verificarToken(conteudo.refresh_token, "refresh");
  if (!payloadRefresh) {
    return { valido: false };
  }

  try {
    const novosTokens = await fonteDadosApi.refresh(conteudo.refresh_token);
    const novoConteudo: ConteudoSessao = {
      access_token: novosTokens.access_token,
      refresh_token: novosTokens.refresh_token,
    };
    return { valido: true, cookieRenovado: JSON.stringify(novoConteudo) };
  } catch {
    return { valido: false };
  }
}

function lerConteudoSessao(request: NextRequest): ConteudoSessao | null {
  const bruto = request.cookies.get(NOME_COOKIE_SESSAO)?.value;
  if (!bruto) {
    return null;
  }
  try {
    return JSON.parse(bruto) as ConteudoSessao;
  } catch {
    return null;
  }
}

async function middlewareModoMock(request: NextRequest): Promise<NextResponse> {
  const { pathname } = request.nextUrl;
  const temSessao = Boolean(request.cookies.get(NOME_COOKIE_SESSAO));

  if (pathname === "/login") {
    if (temSessao) {
      return NextResponse.redirect(new URL("/dashboard", request.url));
    }
    return NextResponse.next();
  }

  if (!temSessao) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  return NextResponse.next();
}

async function middlewareModoApi(request: NextRequest): Promise<NextResponse> {
  const { pathname } = request.nextUrl;
  const conteudo = lerConteudoSessao(request);
  const resultado = conteudo
    ? await avaliarSessao(conteudo)
    : ({ valido: false } as const);

  const cookieRenovado = resultado.valido ? resultado.cookieRenovado : null;

  if (pathname === "/login") {
    if (resultado.valido) {
      return respostaRedirecionando(request, "/dashboard", cookieRenovado);
    }
    return conteudo ? limparCookieSessao(NextResponse.next()) : NextResponse.next();
  }

  if (!resultado.valido) {
    return limparCookieSessao(NextResponse.redirect(new URL("/login", request.url)));
  }

  return respostaSeguindo(request, cookieRenovado);
}

export async function middleware(request: NextRequest) {
  return ehModoApi() ? middlewareModoApi(request) : middlewareModoMock(request);
}

export const config = {
  matcher: [
    "/",
    "/dashboard/:path*",
    "/transacoes/:path*",
    "/contas/:path*",
    "/orcamentos/:path*",
    "/relatorios/:path*",
    "/configuracoes/:path*",
    "/login",
  ],
};
