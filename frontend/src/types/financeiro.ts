export type TipoTransacao = "receita" | "despesa" | "transferencia";

export type AuthTokens = {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
};

export type Usuario = {
  id: string;
  email: string;
  nome: string;
  papel: string;
  tenant_id: string;
};

export type CredenciaisLogin = {
  email: string;
  senha: string;
};

export type CredenciaisSignup = CredenciaisLogin & {
  nome: string;
};

export type Categoria = {
  id: string;
  nome: string;
  tipo: Exclude<TipoTransacao, "transferencia">;
  cor: string | null;
  icone: string | null;
  global: boolean;
};

export type TipoConta =
  | "corrente"
  | "poupanca"
  | "carteira"
  | "cartao_credito";

export type NovaTransacao = {
  tipo: Exclude<TipoTransacao, "transferencia">;
  descricao: string;
  valor: number;
  data: string;
  conta: string;
  categoria?: string;
};

export type NovaConta = {
  nome: string;
  tipo: TipoConta;
  saldo_inicial: number;
  limite?: number;
  dia_fechamento?: number;
  dia_vencimento?: number;
};

export type Conta = {
  id: string;
  nome: string;
  tipo: TipoConta;
  saldo: number;
  limite: number | null;
  dia_fechamento: number | null;
  dia_vencimento: number | null;
  ativo: boolean;
};

export type Transacao = {
  id: string;
  tipo: TipoTransacao;
  descricao: string;
  valor: number;
  categoria: string | null;
  conta: string;
  data: string;
  categoria_id?: string | null;
  conta_id?: string;
};

export type ResumoFinanceiro = {
  receitas: number;
  despesas: number;
  resultado: number;
  quantidade: number;
};

export type StatusOrcamento = "ok" | "alerta" | "estourado";

export type Orcamento = {
  id: string;
  nome: string;
  categoria: string;
  limite: number;
  usado: number;
  disponivel: number;
  percentual: number;
  status: StatusOrcamento;
};

export type NovoOrcamento = {
  categoria: string;
  ano: number;
  mes: number;
  limite: number;
};

export type EvolucaoMensal = {
  ano: number;
  mes: number;
  receitas: number;
  despesas: number;
};

export type GranularidadeRelatorio = "mes" | "trimestre" | "ano";

export type RelatorioCategoria = {
  categoria: string | null;
  cor: string | null;
  tipo: "despesa" | "receita";
  total: number;
  quantidade: number;
};

export type InsightFinanceiro = {
  titulo: string;
  descricao: string;
  tom: "ambar" | "positivo" | "negativo";
};

export type CanalWhatsapp = {
  conectado: boolean;
  telefone?: string;
  conta_padrao_id?: string;
  ativo?: boolean;
};

export type CodigoPareamento = {
  codigo: string;
  expira_em: string; // ISO 8601 (timestamptz do backend)
};
