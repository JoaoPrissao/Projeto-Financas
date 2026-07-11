import type {
  AuthTokens,
  Categoria,
  Conta,
  CredenciaisLogin,
  CredenciaisSignup,
  Transacao,
  Usuario,
} from "@/types/financeiro";
import type {
  FiltrosListagemTransacoes,
  FonteDados,
  ModoFonteDados,
  SessaoAutenticada,
} from "./tipos";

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
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...headers,
    },
  });

  if (!resposta.ok) {
    throw new Error(`Erro ${resposta.status} ao chamar ${caminho}.`);
  }

  return resposta.json() as Promise<T>;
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
};
