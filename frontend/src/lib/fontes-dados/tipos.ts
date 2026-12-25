import type {
  AuthTokens,
  CanalWhatsapp,
  Categoria,
  CodigoPareamento,
  Conta,
  CredenciaisLogin,
  CredenciaisSignup,
  EvolucaoMensal,
  GranularidadeRelatorio,
  InsightFinanceiro,
  NovaConta,
  NovaTransacao,
  NovoOrcamento,
  Orcamento,
  RelatorioCategoria,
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

export type ParametrosRelatorio = {
  granularidade: GranularidadeRelatorio;
  ano?: number;
  mes?: number;
};

export type FonteDados = {
  login: (credenciais: CredenciaisLogin) => Promise<SessaoAutenticada>;
  signup: (credenciais: CredenciaisSignup) => Promise<SessaoAutenticada>;
  refresh: (refreshToken: string) => Promise<AuthTokens>;
  logout: (refreshToken: string) => Promise<void>;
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
  listarEvolucao: (accessToken?: string) => Promise<EvolucaoMensal[]>;
  listarRelatorioCategorias: (
    params: ParametrosRelatorio,
    accessToken?: string,
  ) => Promise<RelatorioCategoria[]>;
  listarInsights: (accessToken?: string) => Promise<InsightFinanceiro[]>;
  obterCanalWhatsapp: (accessToken?: string) => Promise<CanalWhatsapp>;
  parearWhatsapp: (
    contaPadraoId: string,
    accessToken?: string,
  ) => Promise<CodigoPareamento>;
  desparearWhatsapp: (accessToken?: string) => Promise<void>;
};
