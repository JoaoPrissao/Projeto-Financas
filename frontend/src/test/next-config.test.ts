import { describe, expect, it } from "vitest";
import nextConfig from "../../next.config";

describe("next.config", () => {
  it("não expõe X-Powered-By", () => {
    expect(nextConfig.poweredByHeader).toBe(false);
  });

  it("aplica os cabeçalhos de segurança em todas as rotas", async () => {
    const regras = await nextConfig.headers!();
    const regra = regras.find((r) => r.source === "/:path*");

    expect(regra).toBeDefined();
    expect(regra!.headers).toEqual([
      { key: "X-Frame-Options", value: "DENY" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      {
        key: "Permissions-Policy",
        value: "camera=(), microphone=(), geolocation=()",
      },
      {
        key: "Content-Security-Policy",
        value:
          "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
      },
    ]);
  });
});
