import { resolverModoFonteDados } from "./api";
import type { ModoFonteDados } from "./tipos";

export function modoFonteDados(): ModoFonteDados {
  return resolverModoFonteDados(process.env.NEXT_PUBLIC_FONTE_DADOS);
}

export function ehModoApi(): boolean {
  return modoFonteDados() === "api";
}
