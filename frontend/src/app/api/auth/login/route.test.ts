import { describe, expect, it } from "vitest";
import { POST } from "./route";

function requisicaoLogin(corpo: unknown) {
  return new Request("http://localhost/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  });
}

describe("POST /api/auth/login", () => {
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
    expect(dados.erro).toBe("Email ou senha invalidos.");
    expect(resposta.headers.get("set-cookie")).toBeNull();
  });

  it("responde 400 quando faltam campos", async () => {
    const resposta = await POST(requisicaoLogin({ email: "joao@email.com" }));
    expect(resposta.status).toBe(400);
  });
});
