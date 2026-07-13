import { redirect } from "next/navigation";
import { ErroApi } from "@/lib/fontes-dados/api";

export async function comAuthOuLogin<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn();
  } catch (erro) {
    if (erro instanceof ErroApi && (erro.status === 401 || erro.status === 403)) {
      redirect("/api/auth/logout");
    }
    throw erro;
  }
}
