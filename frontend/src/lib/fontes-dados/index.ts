import { fonteDadosApi } from "./api";
import { fonteDadosMock } from "./mock";
import { resolverModoFonteDados } from "./api";

export type {
  FiltrosListagemTransacoes,
  FonteDados,
  ModoFonteDados,
  SessaoAutenticada,
} from "./tipos";

export function obterFonteDados() {
  const modo = resolverModoFonteDados(process.env.NEXT_PUBLIC_FONTE_DADOS);
  return modo === "api" ? fonteDadosApi : fonteDadosMock;
}

export const fonteDados = obterFonteDados();
