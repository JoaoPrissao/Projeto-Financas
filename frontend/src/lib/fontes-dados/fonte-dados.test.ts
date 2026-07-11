import { describe, expect, it } from "vitest";
import { fonteDadosMock } from "./mock";
import { montarUrlApi, resolverModoFonteDados } from "./api";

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
