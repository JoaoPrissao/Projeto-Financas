import {
  categoriasMock,
  contasMock,
  transacoesMock,
  usuarioMock,
} from "@/lib/dados-mock";
import type { AuthTokens, Transacao } from "@/types/financeiro";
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
    throw new Error("Email ou senha invalidos.");
  }

  return {
    tokens: tokensMock,
    usuario: usuarioMock,
  };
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
};
