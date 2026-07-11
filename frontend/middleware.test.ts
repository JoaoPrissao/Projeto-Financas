import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { middleware } from "./src/middleware";
import { NOME_COOKIE_SESSAO } from "@/lib/auth/sessao";

function requisicao(caminho: string, comSessao: boolean) {
  const req = new NextRequest(new URL(`http://localhost${caminho}`));
  if (comSessao) {
    req.cookies.set(NOME_COOKIE_SESSAO, JSON.stringify({ access_token: "x" }));
  }
  return req;
}

describe("middleware de route-guard", () => {
  it("redireciona rota protegida sem sessao para /login", () => {
    const res = middleware(requisicao("/dashboard", false));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/login");
  });

  it("deixa passar rota protegida com sessao", () => {
    const res = middleware(requisicao("/dashboard", true));
    expect(res.headers.get("location")).toBeNull();
  });

  it("redireciona /login com sessao para /dashboard", () => {
    const res = middleware(requisicao("/login", true));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toContain("/dashboard");
  });

  it("deixa passar /login sem sessao", () => {
    const res = middleware(requisicao("/login", false));
    expect(res.headers.get("location")).toBeNull();
  });
});
