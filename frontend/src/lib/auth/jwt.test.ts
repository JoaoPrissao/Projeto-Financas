// @vitest-environment node

import { SignJWT } from "jose";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { precisaRenovar, verificarToken } from "./jwt";

const SEGREDO = "segredo-de-teste-para-jwt-do-middleware";
const SEGREDO_ERRADO = "outro-segredo-completamente-diferente";

async function criarToken(
  payload: Record<string, unknown>,
  expiraEmSegundos: number,
  segredo = SEGREDO,
) {
  const agora = Math.floor(Date.now() / 1000);
  return new SignJWT(payload)
    .setProtectedHeader({ alg: "HS256" })
    .setIssuedAt(agora)
    .setExpirationTime(agora + expiraEmSegundos)
    .sign(new TextEncoder().encode(segredo));
}

describe("verificarToken", () => {
  beforeEach(() => {
    vi.stubEnv("AUTH_SECRET_KEY", SEGREDO);
  });

  it("aceita um access token valido", async () => {
    const token = await criarToken(
      { sub: "u1", tenant_id: "t1", type: "access" },
      3600,
    );

    const payload = await verificarToken(token, "access");

    expect(payload).toMatchObject({ sub: "u1", tenant_id: "t1", type: "access" });
  });

  it("rejeita token com assinatura de outro segredo", async () => {
    const token = await criarToken(
      { sub: "u1", tenant_id: "t1", type: "access" },
      3600,
      SEGREDO_ERRADO,
    );

    expect(await verificarToken(token, "access")).toBeNull();
  });

  it("rejeita token expirado", async () => {
    const token = await criarToken(
      { sub: "u1", tenant_id: "t1", type: "access" },
      -10,
    );

    expect(await verificarToken(token, "access")).toBeNull();
  });

  it("rejeita quando o type nao bate com o esperado", async () => {
    const token = await criarToken(
      { sub: "u1", tenant_id: "t1", type: "refresh" },
      3600,
    );

    expect(await verificarToken(token, "access")).toBeNull();
  });
});

describe("precisaRenovar", () => {
  it("retorna true quando exp esta dentro do buffer", () => {
    const agora = Math.floor(Date.now() / 1000);
    expect(precisaRenovar({ exp: agora + 30 } as never, 60)).toBe(true);
  });

  it("retorna false quando exp esta fora do buffer", () => {
    const agora = Math.floor(Date.now() / 1000);
    expect(precisaRenovar({ exp: agora + 300 } as never, 60)).toBe(false);
  });
});
