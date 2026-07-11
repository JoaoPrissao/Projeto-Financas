export type FonteDados = "mock" | "api";

export function obterFonteDados(valor = process.env.FINANCAS_DATA_SOURCE): FonteDados {
  return valor === "api" ? "api" : "mock";
}

export function obterUrlBaseApi(valor = process.env.FINANCAS_API_URL): string {
  return valor ?? "http://localhost:8000";
}
