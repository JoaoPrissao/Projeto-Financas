import { afterEach, describe, expect, it, vi } from "vitest";
import { fonteDados } from "@/lib/fontes-dados";
import { ErroApi } from "@/lib/fontes-dados/api";
import { POST } from "./route";

function requisicaoLogin(corpo: unknown) {
  return new Request("http://localhost/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
}

describe("POST /api/auth/login", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("autentica credencial mock valida e grava cookie httpOnly", async () => {
    const resposta = await POST(
      requisicaoLogin({ email: "joao@email.com", senha: "senha-forte-123" }),
    );

    expect(resposta.status).toBe(200);
    const setCookie = resposta.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("financas.sessao=");
    expect(setCookie).toContain("HttpOnly");
    expect(setCookie).toContain("mock-access-token");
  });

  it("responde 401 para credencial invalida", async () => {
    const resposta = await POST(
      requisicaoLogin({ email: "joao@email.com", senha: "errada" }),
    );

    expect(resposta.status).toBe(401);
    const dados = await resposta.json();
    expect(dados.erro).toBe("Email ou senha inválidos.");
    expect(resposta.headers.get("set-cookie")).toBeNull();
  });

  it("repassa 429 do backend com a mensagem dele", async () => {
    const mensagem = "Muitas tentativas de login. Tente novamente mais tarde.";
    vi.spyOn(fonteDados, "login").mockRejectedValueOnce(
      new ErroApi(429, mensagem),
    );

    const resposta = await POST(
      requisicaoLogin({ email: "joao@email.com", senha: "qualquer" }),
    );

    expect(resposta.status).toBe(429);
    const dados = await resposta.json();
    expect(dados.erro).toBe(mensagem);
    expect(resposta.headers.get("set-cookie")).toBeNull();
  });

  it("responde 400 quando faltam campos", async () => {
    const resposta = await POST(requisicaoLogin({ email: "joao@email.com" }));
    expect(resposta.status).toBe(400);
  });

  it("responde 415 para text/plain, sem cookie e sem chamar o login", async () => {
    const login = vi.spyOn(fonteDados, "login");
    const resposta = await POST(
      new Request("http://localhost/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "text/plain" },
        body: JSON.stringify({
          email: "joao@email.com",
          senha: "senha-forte-123",
        }),
      }),
    );

    expect(resposta.status).toBe(415);
    expect(resposta.headers.get("set-cookie")).toBeNull();
    expect(login).not.toHaveBeenCalled();
  });

  it("responde 415 quando não há Content-Type", async () => {
    const login = vi.spyOn(fonteDados, "login");
    // Corpo em bytes: com string o Request põe text/plain sozinho.
    const resposta = await POST(
      new Request("http://localhost/api/auth/login", {
        method: "POST",
        body: new TextEncoder().encode(
          JSON.stringify({ email: "joao@email.com", senha: "senha-forte-123" }),
        ),
      }),
    );

    expect(resposta.status).toBe(415);
    expect(resposta.headers.get("set-cookie")).toBeNull();
    expect(login).not.toHaveBeenCalled();
  });

  it("aceita application/json com charset", async () => {
    const resposta = await POST(
      new Request("http://localhost/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json; charset=utf-8" },
        body: JSON.stringify({
          email: "joao@email.com",
          senha: "senha-forte-123",
        }),
      }),
    );

    expect(resposta.status).toBe(200);
    expect(resposta.headers.get("set-cookie") ?? "").toContain(
      "financas.sessao=",
    );
  });
});
