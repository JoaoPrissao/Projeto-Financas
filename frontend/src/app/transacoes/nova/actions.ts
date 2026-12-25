"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import type { NovaTransacao } from "@/types/financeiro";

export type EstadoFormularioTransacao = {
  erro?: string;
};

function textoObrigatorio(formData: FormData, campo: string): string {
  return String(formData.get(campo) ?? "").trim();
}

export async function criarTransacaoAction(
  _estadoAnterior: EstadoFormularioTransacao,
  formData: FormData,
): Promise<EstadoFormularioTransacao> {
  const sessao = await obterSessaoAtual();
  const categoria = textoObrigatorio(formData, "categoria");
  const dados: NovaTransacao = {
    tipo: textoObrigatorio(formData, "tipo") as NovaTransacao["tipo"],
    descricao: textoObrigatorio(formData, "descricao"),
    valor: Number(textoObrigatorio(formData, "valor")),
    data: textoObrigatorio(formData, "data"),
    conta: textoObrigatorio(formData, "conta"),
    ...(categoria ? { categoria } : {}),
  };

  try {
    await fonteDados.criarTransacao(dados, sessao?.access_token);
  } catch (erro) {
    if (erro instanceof ErroApi && (erro.status === 401 || erro.status === 403)) {
      redirect("/login");
    }
    return {
      erro: erro instanceof Error ? erro.message : "Não foi possível criar a transação.",
    };
  }

  revalidatePath("/dashboard");
  revalidatePath("/transacoes");
  redirect("/transacoes");
}
