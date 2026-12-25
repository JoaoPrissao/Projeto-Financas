import {
  categoriasMock,
  contasMock,
  evolucaoMock,
  insightsFinanceirosMock,
  orcamentosMock,
  relatorioCategoriasMock,
  transacoesMock,
  usuarioMock,
} from "@/lib/dados-mock";
import type { AuthTokens, Conta, Transacao } from "@/types/financeiro";
import type {
  FiltrosListagemTransacoes,
  FonteDados,
  SessaoAutenticada,
} from "./tipos";

const tokensMock: AuthTokens = {
  access_token: "mock-access-token",
  refresh_token: "mock-refresh-token",
  token_type: "bearer",
};

function ordenarPorDataDesc(transacoes: Transacao[]): Transacao[] {
  return [...transacoes].sort((a, b) => b.data.localeCompare(a.data));
}

function filtrarPorContratoApi(
  transacoes: Transacao[],
  filtros: FiltrosListagemTransacoes = {},
): Transacao[] {
  const filtradas = ordenarPorDataDesc(transacoes).filter((transacao) => {
    const bateTipo = !filtros.tipo || transacao.tipo === filtros.tipo;
    const bateInicio =
      !filtros.data_inicio || transacao.data >= filtros.data_inicio;
    const bateFim = !filtros.data_fim || transacao.data <= filtros.data_fim;

    return bateTipo && bateInicio && bateFim;
  });

  const offset = filtros.offset ?? 0;
  const limit = filtros.limit ?? filtradas.length;
  return filtradas.slice(offset, offset + limit);
}

function autenticarMock(email: string, senha: string): SessaoAutenticada {
  const emailNormalizado = email.trim().toLowerCase();
  if (emailNormalizado !== usuarioMock.email || senha !== "senha-forte-123") {
    throw new Error("Email ou senha inválidos.");
  }

  return {
    tokens: tokensMock,
    usuario: usuarioMock,
  };
}

function criarIdMock(prefixo: string): string {
  return globalThis.crypto?.randomUUID?.() ?? `${prefixo}-${Date.now()}`;
}

export const fonteDadosMock: FonteDados = {
  async login(credenciais) {
    return autenticarMock(credenciais.email, credenciais.senha);
  },
  async signup(credenciais) {
    return {
      tokens: tokensMock,
      usuario: {
        ...usuarioMock,
        email: credenciais.email.trim().toLowerCase(),
        nome: credenciais.nome,
      },
    };
  },
  async refresh() {
    return tokensMock;
  },
  async logout() {
    // Sem estado a revogar no mock.
  },
  async obterUsuarioAtual() {
    return usuarioMock;
  },
  async listarCategorias() {
    return categoriasMock;
  },
  async listarContas() {
    return contasMock;
  },
  async listarTransacoes(filtros) {
    return filtrarPorContratoApi(transacoesMock, filtros);
  },
  async criarTransacao(dados) {
    return {
      id: criarIdMock("transacao"),
      tipo: dados.tipo,
      descricao: dados.descricao,
      valor: dados.valor,
      categoria: dados.categoria ?? null,
      conta: dados.conta,
      data: dados.data,
      categoria_id: null,
    };
  },
  async criarConta(dados): Promise<Conta> {
    return {
      id: criarIdMock("conta"),
      nome: dados.nome,
      tipo: dados.tipo,
      saldo: dados.saldo_inicial,
      limite: dados.limite ?? null,
      dia_fechamento: dados.dia_fechamento ?? null,
      dia_vencimento: dados.dia_vencimento ?? null,
      ativo: true,
    };
  },
  async listarOrcamentos() {
    return orcamentosMock;
  },
  async criarOrcamento(dados) {
    return {
      id: criarIdMock("orcamento"),
      nome: dados.categoria,
      categoria: dados.categoria,
      limite: dados.limite,
      usado: 0,
      disponivel: dados.limite,
      percentual: 0,
      status: "ok",
    };
  },
  async listarEvolucao() {
    return evolucaoMock;
  },
  async listarRelatorioCategorias() {
    return relatorioCategoriasMock;
  },
  async listarInsights() {
    return insightsFinanceirosMock;
  },
  async obterCanalWhatsapp() {
    return {
      conectado: true,
      telefone: "5511990001122",
      conta_padrao_id: contasMock[0]?.id,
      ativo: true,
    };
  },
  async parearWhatsapp() {
    return {
      codigo: "483920",
      expira_em: new Date(Date.now() + 10 * 60 * 1000).toISOString(),
    };
  },
  async desparearWhatsapp() {
    // Demo: sem persistência.
  },
};
