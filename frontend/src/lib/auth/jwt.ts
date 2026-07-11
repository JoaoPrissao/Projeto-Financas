import { jwtVerify, type JWTPayload } from "jose";

export type PayloadSessao = JWTPayload & {
  sub: string;
  tenant_id: string;
  type: "access" | "refresh";
};

function segredo(): Uint8Array {
  const chave = process.env.AUTH_SECRET_KEY;
  if (!chave) {
    throw new Error("AUTH_SECRET_KEY nao configurada.");
  }
  return new TextEncoder().encode(chave);
}

export async function verificarToken(
  token: string,
  tipoEsperado: "access" | "refresh",
): Promise<PayloadSessao | null> {
  try {
    const { payload } = await jwtVerify(token, segredo());
    if (
      payload.type !== tipoEsperado ||
      typeof payload.sub !== "string" ||
      typeof payload.tenant_id !== "string"
    ) {
      return null;
    }
    return payload as PayloadSessao;
  } catch {
    return null;
  }
}

export function precisaRenovar(
  payload: Pick<PayloadSessao, "exp">,
  bufferSegundos: number,
): boolean {
  const agora = Math.floor(Date.now() / 1000);
  const exp = payload.exp ?? 0;
  return exp - agora <= bufferSegundos;
}
