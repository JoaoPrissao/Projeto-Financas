import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ErroApi, fonteDadosApi, montarUrlApi } from "./api";

const BASE = "http://localhost:8000/api/v1";

const tokens = {
  access_token: "a1",
  refresh_token: "r1",
  token_type: "bearer",
};
const usuario = { id: "u1", email: "ana@ex.com", nome: "Ana" };

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status });
}

function cabecalhos(init: RequestInit | undefined) {
  return (init?.headers ?? {}) as Record<string, string>;
}

describe("fonteDadosApi: autenticacao, listagens e erros", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", BASE);
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("login faz POST de credenciais e depois GET /auth/me com o access token", async () => {
    const fetchSpy = vi
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(json(tokens))
      .mockResolvedValueOnce(json(usuario));

    const sessao = await fonteDadosApi.login({
      email: "ana@ex.com",
      senha: "segredo-123",
    });

    expect(sessao).toEqual({ tokens, usuario });
    expect(fetchSpy).toHaveBeenCalledTimes(2);

    const [url1, init1] = fetchSpy.mock.calls[0];
    expect(url1).toBe(`${BASE}/auth/login`);
    expect(init1?.method).toBe("POST");
    expect(JSON.parse(init1?.body as string)).toEqual({
      email: "ana@ex.com",
      senha: "segredo-123",
    });
    expect(cabecalhos(init1)).not.toHaveProperty("Authorization");

    const [url2, init2] = fetchSpy.mock.calls[1];
    expect(url2).toBe(`${BASE}/auth/me`);
    expect(cabecalhos(init2).Authorization).toBe("Bearer a1");
  });

  it("signup segue o mesmo fluxo em /auth/signup", async () => {
    const fetchSpy = vi
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(json(tokens, 201))
      .mockResolvedValueOnce(json(usuario));

    const sessao = await fonteDadosApi.signup({
      nome: "Ana",
      email: "ana@ex.com",
      senha: "segredo-123",
    });

    expect(sessao).toEqual({ tokens, usuario });
    const [url1, init1] = fetchSpy.mock.calls[0];
    expect(url1).toBe(`${BASE}/auth/signup`);
    expect(init1?.method).toBe("POST");
    expect(cabecalhos(init1)).not.toHaveProperty("Authorization");
    const [url2, init2] = fetchSpy.mock.calls[1];
    expect(url2).toBe(`${BASE}/auth/me`);
    expect(cabecalhos(init2).Authorization).toBe("Bearer a1");
  });

  it("login com 401 nao chama /auth/me", async () => {
    const fetchSpy = vi
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(json({ detail: "Credenciais inválidas." }, 401));

    await expect(
      fonteDadosApi.login({ email: "ana@ex.com", senha: "errada" }),
    ).rejects.toMatchObject({
      name: "ErroApi",
      status: 401,
      message: "Credenciais inválidas.",
    });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("refresh envia o refresh_token no corpo, sem Authorization", async () => {
    const fetchSpy = vi
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(json(tokens));

    const resultado = await fonteDadosApi.refresh("r1");

    expect(resultado).toEqual(tokens);
    const [url, init] = fetchSpy.mock.calls[0];
    expect(url).toBe(`${BASE}/auth/refresh`);
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual({ refresh_token: "r1" });
    expect(cabecalhos(init)).not.toHaveProperty("Authorization");
  });

  it("obterUsuarioAtual, listarCategorias e listarContas usam GET com Bearer", async () => {
    const fetchSpy = vi
      .spyOn(global, "fetch")
      .mockResolvedValueOnce(json(usuario))
      .mockResolvedValueOnce(json([]))
      .mockResolvedValueOnce(json([]));

    await fonteDadosApi.obterUsuarioAtual("tk");
    await fonteDadosApi.listarCategorias("tk");
    await fonteDadosApi.listarContas("tk");

    const urls = fetchSpy.mock.calls.map(([url]) => url);
    expect(urls).toEqual([
      `${BASE}/auth/me`,
      `${BASE}/categorias`,
      `${BASE}/contas`,
    ]);
    for (const [, init] of fetchSpy.mock.calls) {
      expect([undefined, "GET"]).toContain(init?.method);
      expect(cabecalhos(init).Authorization).toBe("Bearer tk");
    }
  });

  it("listarTransacoes omite filtros vazios da query string", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValueOnce(json([]));

    await fonteDadosApi.listarTransacoes(
      {
        tipo: "despesa",
        data_inicio: "",
        data_fim: undefined,
        limit: 10,
        offset: 0,
      },
      "tk",
    );

    expect(fetchSpy.mock.calls[0][0]).toBe(
      `${BASE}/transacoes?tipo=despesa&limit=10&offset=0`,
    );
  });

  it("erro com corpo nao-JSON usa a mensagem padrao", async () => {
    vi.spyOn(global, "fetch").mockResolvedValueOnce(
      new Response("<html>", { status: 502 }),
    );

    const erro = await fonteDadosApi.listarContas("tk").catch((e) => e);

    expect(erro).toBeInstanceOf(ErroApi);
    expect(erro.status).toBe(502);
    expect(erro.message).toBe("Erro 502 ao chamar /contas.");
  });

  it("detail em lista (422 do FastAPI) usa a mensagem padrao", async () => {
    vi.spyOn(global, "fetch").mockResolvedValueOnce(
      json({ detail: [{ loc: ["body"], msg: "x" }] }, 422),
    );

    const erro = await fonteDadosApi.listarTransacoes({}, "tk").catch((e) => e);

    expect(erro).toBeInstanceOf(ErroApi);
    expect(erro.status).toBe(422);
    expect(erro.message).toBe("Erro 422 ao chamar /transacoes.");
  });
});

describe("montarUrlApi", () => {
  it("normaliza barras na base e no caminho", () => {
    expect(montarUrlApi("contas", "http://h/api/v1/")).toBe(
      "http://h/api/v1/contas",
    );
    expect(montarUrlApi("/contas", "http://h/api/v1")).toBe(
      "http://h/api/v1/contas",
    );
  });
});
