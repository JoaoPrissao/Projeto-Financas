import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fonteDadosMock } from "./mock";
import {
  ErroApi,
  fonteDadosApi,
  montarUrlApi,
  resolverModoFonteDados,
} from "./api";

describe("fonteDadosMock", () => {
  it("lista transacoes com filtros compatíveis com a API", async () => {
    const transacoes = await fonteDadosMock.listarTransacoes({
      tipo: "despesa",
      data_inicio: "2026-07-01",
      data_fim: "2026-07-31",
      limit: 2,
      offset: 1,
    });

    expect(transacoes).toHaveLength(2);
    expect(transacoes.every((transacao) => transacao.tipo === "despesa")).toBe(
      true,
    );
    expect(transacoes[0]?.descricao).toBe("Mercado");
  });

  it("autentica usuario mock sem chamar API real", async () => {
    const sessao = await fonteDadosMock.login({
      email: " joao@email.com ",
      senha: "senha-forte-123",
    });

    expect(sessao.usuario.email).toBe("joao@email.com");
    expect(sessao.tokens.token_type).toBe("bearer");
  });

  it("logout do mock nao faz nada", async () => {
    await expect(fonteDadosMock.logout("x")).resolves.toBeUndefined();
  });

  it("simula criacao de transacao sem persistir na listagem mock", async () => {
    const transacao = await fonteDadosMock.criarTransacao({
      tipo: "despesa",
      descricao: "Cafe",
      valor: 12.5,
      data: "2026-07-13",
      conta: "Conta corrente",
      categoria: "Alimentacao",
    });

    expect(transacao).toMatchObject({
      tipo: "despesa",
      descricao: "Cafe",
      valor: 12.5,
      data: "2026-07-13",
      conta: "Conta corrente",
      categoria: "Alimentacao",
    });
    expect(transacao.id).toEqual(expect.any(String));

    const transacoes = await fonteDadosMock.listarTransacoes({ limit: 100 });
    expect(transacoes.some((item) => item.id === transacao.id)).toBe(false);
  });

  it("simula criacao de conta sem persistir na listagem mock", async () => {
    const conta = await fonteDadosMock.criarConta({
      nome: "Reserva",
      tipo: "poupanca",
      saldo_inicial: 800,
    });

    expect(conta).toMatchObject({
      nome: "Reserva",
      tipo: "poupanca",
      saldo: 800,
      limite: null,
      dia_fechamento: null,
      dia_vencimento: null,
      ativo: true,
    });
    expect(conta.id).toEqual(expect.any(String));

    const contas = await fonteDadosMock.listarContas();
    expect(contas.some((item) => item.id === conta.id)).toBe(false);
  });

  it("lista orcamentos mock na forma do backend", async () => {
    const orcamentos = await fonteDadosMock.listarOrcamentos();

    expect(orcamentos).toHaveLength(4);
    expect(orcamentos[0]).toMatchObject({
      categoria: "Moradia",
      limite: 3000,
      usado: 2400,
      status: "alerta",
    });
  });

  it("lista evolucao mock com 12 meses", async () => {
    const evolucao = await fonteDadosMock.listarEvolucao();

    expect(evolucao).toHaveLength(12);
    expect(evolucao[11]).toMatchObject({ ano: 2026, mes: 7, receitas: 5200 });
  });

  it("lista relatorio de categorias mock (ignora granularidade)", async () => {
    const cats = await fonteDadosMock.listarRelatorioCategorias({
      granularidade: "ano",
    });

    expect(
      cats.some((c) => c.categoria === "Moradia" && c.tipo === "despesa"),
    ).toBe(true);
    expect(cats.every((c) => "cor" in c)).toBe(true);
  });

  it("lista insights mock", async () => {
    const insights = await fonteDadosMock.listarInsights();

    expect(insights.length).toBeGreaterThan(0);
    expect(insights[0]).toHaveProperty("tom");
  });

  it("simula criacao de orcamento sem persistir na listagem mock", async () => {
    const orcamento = await fonteDadosMock.criarOrcamento({
      categoria: "Lazer",
      ano: 2026,
      mes: 7,
      limite: 400,
    });

    expect(orcamento).toMatchObject({
      categoria: "Lazer",
      nome: "Lazer",
      limite: 400,
      usado: 0,
      disponivel: 400,
      percentual: 0,
      status: "ok",
    });
    expect(orcamento.id).toEqual(expect.any(String));

    const orcamentos = await fonteDadosMock.listarOrcamentos();
    expect(orcamentos.some((item) => item.id === orcamento.id)).toBe(false);
  });

  it("retorna vinculo de exemplo do canal de whatsapp", async () => {
    const canal = await fonteDadosMock.obterCanalWhatsapp();
    expect(canal.conectado).toBe(true);
    expect(canal.telefone).toEqual(expect.any(String));
    expect(canal.conta_padrao_id).toBe("conta-corrente");
  });

  it("gera codigo de pareamento fake com validade futura", async () => {
    const codigo = await fonteDadosMock.parearWhatsapp("conta-corrente");
    expect(codigo.codigo).toMatch(/^\d{6}$/);
    expect(new Date(codigo.expira_em).getTime()).toBeGreaterThan(Date.now());
  });
});

describe("selecao da fonte de dados", () => {
  it("usa mock como modo padrao", () => {
    expect(resolverModoFonteDados()).toBe("mock");
    expect(resolverModoFonteDados("api")).toBe("api");
    expect(resolverModoFonteDados("qualquer-coisa")).toBe("mock");
  });

  it("monta urls com prefixo /api/v1", () => {
    expect(montarUrlApi("/transacoes", "http://localhost:8000/api/v1")).toBe(
      "http://localhost:8000/api/v1/transacoes",
    );
  });
});

describe("fetchJson via fonteDadosApi", () => {
  beforeEach(() => {
    vi.stubEnv("NEXT_PUBLIC_API_URL", "http://localhost:8000/api/v1");
  });

  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("lanca ErroApi com o status da resposta nao-ok", async () => {
    vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "nao autorizado" }), {
        status: 401,
      }),
    );

    await expect(fonteDadosApi.listarContas("token")).rejects.toMatchObject({
      status: 401,
    });
    await expect(fonteDadosApi.listarContas("token")).rejects.toBeInstanceOf(
      ErroApi,
    );
  });

  it("usa o detail retornado pela API como mensagem de erro", async () => {
    vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "Conta obrigatoria" }), {
        status: 422,
      }),
    );

    await expect(fonteDadosApi.listarContas("token")).rejects.toMatchObject({
      message: "Conta obrigatoria",
      status: 422,
    });
  });

  it("envia POST /transacoes com token e corpo da nova transacao", async () => {
    const resposta = {
      id: "t-nova",
      tipo: "despesa",
      descricao: "Mercado",
      valor: 130.45,
      categoria: "Alimentacao",
      conta: "Conta corrente",
      data: "2026-07-13",
    };
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(resposta), { status: 201 }),
    );

    await expect(
      fonteDadosApi.criarTransacao(
        {
          tipo: "despesa",
          descricao: "Mercado",
          valor: 130.45,
          data: "2026-07-13",
          conta: "Conta corrente",
          categoria: "Alimentacao",
        },
        "token-api",
      ),
    ).resolves.toEqual(resposta);

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/transacoes",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          tipo: "despesa",
          descricao: "Mercado",
          valor: 130.45,
          data: "2026-07-13",
          conta: "Conta corrente",
          categoria: "Alimentacao",
        }),
        headers: expect.objectContaining({
          Authorization: "Bearer token-api",
          "Content-Type": "application/json",
        }),
      }),
    );
  });

  it("envia POST /contas com token e corpo da nova conta", async () => {
    const resposta = {
      id: "conta-nova",
      nome: "Cartao viagem",
      tipo: "cartao_credito",
      saldo: 0,
      limite: 3000,
      dia_fechamento: 8,
      dia_vencimento: 15,
      ativo: true,
    };
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(resposta), { status: 201 }),
    );

    await expect(
      fonteDadosApi.criarConta(
        {
          nome: "Cartao viagem",
          tipo: "cartao_credito",
          saldo_inicial: 0,
          limite: 3000,
          dia_fechamento: 8,
          dia_vencimento: 15,
        },
        "token-api",
      ),
    ).resolves.toEqual(resposta);

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/contas",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          nome: "Cartao viagem",
          tipo: "cartao_credito",
          saldo_inicial: 0,
          limite: 3000,
          dia_fechamento: 8,
          dia_vencimento: 15,
        }),
        headers: expect.objectContaining({
          Authorization: "Bearer token-api",
          "Content-Type": "application/json",
        }),
      }),
    );
  });

  it("busca GET /orcamentos com o token da sessao", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );

    await fonteDadosApi.listarOrcamentos("token-api");

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/orcamentos",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer token-api" }),
      }),
    );
  });

  it("envia POST /orcamentos com token e corpo do novo orcamento", async () => {
    const resposta = {
      id: "orc-nova",
      nome: "Lazer",
      categoria: "Lazer",
      limite: 400,
      usado: 0,
      disponivel: 400,
      percentual: 0,
      status: "ok",
    };
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(resposta), { status: 201 }),
    );

    await expect(
      fonteDadosApi.criarOrcamento(
        { categoria: "Lazer", ano: 2026, mes: 7, limite: 400 },
        "token-api",
      ),
    ).resolves.toEqual(resposta);

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/orcamentos",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          categoria: "Lazer",
          ano: 2026,
          mes: 7,
          limite: 400,
        }),
        headers: expect.objectContaining({
          Authorization: "Bearer token-api",
          "Content-Type": "application/json",
        }),
      }),
    );
  });

  it("busca GET /relatorios/evolucao com o token", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );

    await fonteDadosApi.listarEvolucao("token-api");

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/relatorios/evolucao",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer token-api" }),
      }),
    );
  });

  it("busca GET /relatorios com granularidade e ancora", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );

    await fonteDadosApi.listarRelatorioCategorias(
      { granularidade: "trimestre", ano: 2026, mes: 7 },
      "token-api",
    );

    const url = fetchSpy.mock.calls[0]?.[0] as string;
    expect(url).toContain("/api/v1/relatorios?");
    expect(url).toContain("granularidade=trimestre");
    expect(url).toContain("ano=2026");
    expect(url).toContain("mes=7");
  });

  it("busca GET /relatorios/insights com o token", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );

    await fonteDadosApi.listarInsights("token-api");

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/relatorios/insights",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer token-api" }),
      }),
    );
  });

  it("passa um AbortSignal para o fetch (timeout configurado)", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );

    await fonteDadosApi.listarContas("token");

    const opcoes = fetchSpy.mock.calls[0]?.[1];
    expect(opcoes?.signal).toBeInstanceOf(AbortSignal);
  });

  it("busca GET /whatsapp/canal com o token da sessao", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ conectado: false }), { status: 200 }),
    );

    await fonteDadosApi.obterCanalWhatsapp("token-api");

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/whatsapp/canal",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer token-api" }),
      }),
    );
  });

  it("envia POST /whatsapp/parear com token e conta_padrao_id", async () => {
    const resposta = { codigo: "123456", expira_em: "2026-07-17T12:00:00Z" };
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify(resposta), { status: 201 }),
    );

    await expect(
      fonteDadosApi.parearWhatsapp("conta-9", "token-api"),
    ).resolves.toEqual(resposta);

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/whatsapp/parear",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ conta_padrao_id: "conta-9" }),
        headers: expect.objectContaining({
          Authorization: "Bearer token-api",
          "Content-Type": "application/json",
        }),
      }),
    );
  });

  it("envia POST /auth/logout com o refresh e aceita 204", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(null, { status: 204 }),
    );

    await expect(fonteDadosApi.logout("refresh-api")).resolves.toBeUndefined();

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/auth/logout",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ refresh_token: "refresh-api" }),
      }),
    );
    const cabecalhos = fetchSpy.mock.calls[0]?.[1]?.headers as Record<string, string>;
    expect(cabecalhos).not.toHaveProperty("Authorization");
  });

  it("envia DELETE /whatsapp/canal sem exigir corpo na resposta", async () => {
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(null, { status: 204 }),
    );

    await expect(
      fonteDadosApi.desparearWhatsapp("token-api"),
    ).resolves.toBeUndefined();

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/whatsapp/canal",
      expect.objectContaining({
        method: "DELETE",
        headers: expect.objectContaining({ Authorization: "Bearer token-api" }),
      }),
    );
  });
});
