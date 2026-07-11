import { NextResponse, type NextRequest } from "next/server";
import { NOME_COOKIE_SESSAO } from "@/lib/auth/sessao";

export function middleware(request: NextRequest) {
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

export const config = {
  matcher: [
    "/",
    "/dashboard/:path*",
    "/transacoes/:path*",
    "/orcamentos/:path*",
    "/relatorios/:path*",
    "/login",
  ],
};
