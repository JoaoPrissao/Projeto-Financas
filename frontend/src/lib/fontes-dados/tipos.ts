import type {
  AuthTokens,
  Categoria,
  Conta,
  CredenciaisLogin,
  CredenciaisSignup,
  NovaConta,
  NovaTransacao,
  NovoOrcamento,
  Orcamento,
  TipoTransacao,
  Transacao,
  Usuario,
} from "@/types/financeiro";

export type ModoFonteDados = "mock" | "api";

export type FiltrosListagemTransacoes = {
  tipo?: TipoTransacao;
  data_inicio?: string;
  data_fim?: string;
  limit?: number;
  offset?: number;
};

export type SessaoAutenticada = {
  tokens: AuthTokens;
  usuario: Usuario;
};

export type FonteDados = {
  login: (credenciais: CredenciaisLogin) => Promise<SessaoAutenticada>;
  signup: (credenciais: CredenciaisSignup) => Promise<SessaoAutenticada>;
  refresh: (refreshToken: string) => Promise<AuthTokens>;
  obterUsuarioAtual: (accessToken: string) => Promise<Usuario>;
  listarCategorias: (accessToken?: string) => Promise<Categoria[]>;
  listarContas: (accessToken?: string) => Promise<Conta[]>;
  listarTransacoes: (
    filtros?: FiltrosListagemTransacoes,
    accessToken?: string,
  ) => Promise<Transacao[]>;
  criarTransacao: (
    dados: NovaTransacao,
    accessToken?: string,
  ) => Promise<Transacao>;
  criarConta: (dados: NovaConta, accessToken?: string) => Promise<Conta>;
  listarOrcamentos: (accessToken?: string) => Promise<Orcamento[]>;
  criarOrcamento: (
    dados: NovoOrcamento,
    accessToken?: string,
  ) => Promise<Orcamento>;
};
