import type {
  AuthTokens,
  CanalWhatsapp,
  Categoria,
  CodigoPareamento,
  Conta,
  CredenciaisLogin,
  CredenciaisSignup,
  EvolucaoMensal,
  InsightFinanceiro,
  NovaConta,
  NovaTransacao,
  NovoOrcamento,
  Orcamento,
  RelatorioCategoria,
  Transacao,
  Usuario,
} from "@/types/financeiro";
import type {
  FiltrosListagemTransacoes,
  FonteDados,
  ModoFonteDados,
  ParametrosRelatorio,
  SessaoAutenticada,
} from "./tipos";

export class ErroApi extends Error {
  status: number;

  constructor(status: number, mensagem: string) {
    super(mensagem);
    this.name = "ErroApi";
    this.status = status;
  }
}

const TIMEOUT_MS = 5000;

export const API_URL_PADRAO = "http://localhost:8000/api/v1";

export function resolverModoFonteDados(modo?: string): ModoFonteDados {
  return modo === "api" ? "api" : "mock";
}

export function montarUrlApi(
  caminho: string,
  baseUrl = process.env.NEXT_PUBLIC_API_URL ?? API_URL_PADRAO,
  parametros?: Record<string, string | number | undefined>,
): string {
  const base = baseUrl.replace(/\/$/, "");
  const caminhoNormalizado = caminho.startsWith("/") ? caminho : `/${caminho}`;
  const url = new URL(`${base}${caminhoNormalizado}`);

  Object.entries(parametros ?? {}).forEach(([chave, valor]) => {
    if (valor !== undefined && valor !== "") {
      url.searchParams.set(chave, String(valor));
    }
  });

  return url.toString();
}

async function fetchJson<T>(
  caminho: string,
  opcoes: RequestInit & {
    accessToken?: string;
    parametros?: Record<string, string | number | undefined>;
  } = {},
): Promise<T> {
  const { accessToken, headers, parametros, ...requestInit } = opcoes;
  const resposta = await fetch(montarUrlApi(caminho, undefined, parametros), {
    ...requestInit,
    signal: AbortSignal.timeout(TIMEOUT_MS),
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...headers,
    },
  });

  await lancarSeErroApi(resposta, caminho);
  return resposta.json() as Promise<T>;
}

async function lancarSeErroApi(resposta: Response, caminho: string): Promise<void> {
  if (resposta.ok) {
    return;
  }
  const corpo = await resposta.json().catch(() => null);
  const detail =
    corpo && typeof corpo === "object" && "detail" in corpo ? corpo.detail : null;
  const mensagem =
    typeof detail === "string"
      ? detail
      : `Erro ${resposta.status} ao chamar ${caminho}.`;
  throw new ErroApi(resposta.status, mensagem);
}

async function fetchSemCorpo(
  caminho: string,
  opcoes: RequestInit & { accessToken?: string } = {},
): Promise<void> {
  const { accessToken, headers, ...requestInit } = opcoes;
  const resposta = await fetch(montarUrlApi(caminho), {
    ...requestInit,
    signal: AbortSignal.timeout(TIMEOUT_MS),
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...headers,
    },
  });
  await lancarSeErroApi(resposta, caminho);
}

async function autenticar(
  caminho: "/auth/login" | "/auth/signup",
  credenciais: CredenciaisLogin | CredenciaisSignup,
): Promise<SessaoAutenticada> {
  const tokens = await fetchJson<AuthTokens>(caminho, {
    method: "POST",
    body: JSON.stringify(credenciais),
  });
  const usuario = await fetchJson<Usuario>("/auth/me", {
    accessToken: tokens.access_token,
  });

  return { tokens, usuario };
}

export const fonteDadosApi: FonteDados = {
  async login(credenciais) {
    return autenticar("/auth/login", credenciais);
  },
  async signup(credenciais) {
    return autenticar("/auth/signup", credenciais);
  },
  async refresh(refreshToken) {
    return fetchJson<AuthTokens>("/auth/refresh", {
      method: "POST",
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
  },
  async logout(refreshToken) {
    await fetchSemCorpo("/auth/logout", {
      method: "POST",
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
  },
  async obterUsuarioAtual(accessToken) {
    return fetchJson<Usuario>("/auth/me", { accessToken });
  },
  async listarCategorias(accessToken) {
    return fetchJson<Categoria[]>("/categorias", { accessToken });
  },
  async listarContas(accessToken) {
    return fetchJson<Conta[]>("/contas", { accessToken });
  },
  async listarTransacoes(filtros: FiltrosListagemTransacoes = {}, accessToken) {
    return fetchJson<Transacao[]>("/transacoes", {
      accessToken,
      parametros: filtros,
    });
  },
  async criarTransacao(dados: NovaTransacao, accessToken) {
    return fetchJson<Transacao>("/transacoes", {
      method: "POST",
      body: JSON.stringify(dados),
      accessToken,
    });
  },
  async criarConta(dados: NovaConta, accessToken) {
    return fetchJson<Conta>("/contas", {
      method: "POST",
      body: JSON.stringify(dados),
      accessToken,
    });
  },
  async listarOrcamentos(accessToken) {
    return fetchJson<Orcamento[]>("/orcamentos", { accessToken });
  },
  async criarOrcamento(dados: NovoOrcamento, accessToken) {
    return fetchJson<Orcamento>("/orcamentos", {
      method: "POST",
      body: JSON.stringify(dados),
      accessToken,
    });
  },
  async listarEvolucao(accessToken) {
    return fetchJson<EvolucaoMensal[]>("/relatorios/evolucao", {
      accessToken,
    });
  },
  async listarRelatorioCategorias(params: ParametrosRelatorio, accessToken) {
    return fetchJson<RelatorioCategoria[]>("/relatorios", {
      accessToken,
      parametros: {
        granularidade: params.granularidade,
        ano: params.ano,
        mes: params.mes,
      },
    });
  },
  async listarInsights(accessToken) {
    return fetchJson<InsightFinanceiro[]>("/relatorios/insights", {
      accessToken,
    });
  },
  async obterCanalWhatsapp(accessToken) {
    return fetchJson<CanalWhatsapp>("/whatsapp/canal", { accessToken });
  },
  async parearWhatsapp(contaPadraoId, accessToken) {
    return fetchJson<CodigoPareamento>("/whatsapp/parear", {
      method: "POST",
      body: JSON.stringify({ conta_padrao_id: contaPadraoId }),
      accessToken,
    });
  },
  async desparearWhatsapp(accessToken) {
    await fetchSemCorpo("/whatsapp/canal", { method: "DELETE", accessToken });
  },
};
