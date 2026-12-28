"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import type { NovoOrcamento } from "@/types/financeiro";

export type EstadoFormularioOrcamento = {
  erro?: string;
};

export async function criarOrcamentoAction(
  _estadoAnterior: EstadoFormularioOrcamento,
  formData: FormData,
): Promise<EstadoFormularioOrcamento> {
  const sessao = await obterSessaoAtual();
  const agora = new Date();
  const dados: NovoOrcamento = {
    categoria: String(formData.get("categoria") ?? "").trim(),
    ano: agora.getFullYear(),
    mes: agora.getMonth() + 1,
    limite: Number(String(formData.get("limite") ?? "").trim()),
  };

  try {
    await fonteDados.criarOrcamento(dados, sessao?.access_token);
  } catch (erro) {
    if (erro instanceof ErroApi && (erro.status === 401 || erro.status === 403)) {
      redirect("/login");
    }
    return {
      erro:
        erro instanceof Error
          ? erro.message
          : "Não foi possível criar o orçamento.",
    };
  }

  revalidatePath("/orcamentos");
  redirect("/orcamentos");
}
