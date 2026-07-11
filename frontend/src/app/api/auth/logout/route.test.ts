import { describe, expect, it } from "vitest";
import { POST } from "./route";

describe("POST /api/auth/logout", () => {
  it("expira o cookie de sessao", async () => {
    const resposta = await POST();

    expect(resposta.status).toBe(200);
    const setCookie = resposta.headers.get("set-cookie") ?? "";
    expect(setCookie).toContain("financas.sessao=");
    expect(setCookie).toContain("Max-Age=0");
  });
});
