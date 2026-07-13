import { afterEach, describe, expect, it, vi } from "vitest";
import { ehModoApi, modoFonteDados } from "./modo";

describe("modoFonteDados", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("retorna api quando NEXT_PUBLIC_FONTE_DADOS esta em api", () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    expect(modoFonteDados()).toBe("api");
    expect(ehModoApi()).toBe(true);
  });

  it("retorna mock como padrao para exibir o modo demo", () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "qualquer-coisa");

    expect(modoFonteDados()).toBe("mock");
    expect(ehModoApi()).toBe(false);
  });
});
