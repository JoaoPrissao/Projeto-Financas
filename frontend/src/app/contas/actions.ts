"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import type { NovaConta } from "@/types/financeiro";

export type EstadoFormularioConta = {
  erro?: string;
};

function textoObrigatorio(formData: FormData, campo: string): string {
  return String(formData.get(campo) ?? "").trim();
}

function numeroObrigatorio(formData: FormData, campo: string): number {
  return Number(textoObrigatorio(formData, campo));
}

export async function criarContaAction(
  _estadoAnterior: EstadoFormularioConta,
  formData: FormData,
): Promise<EstadoFormularioConta> {
  const sessao = await obterSessaoAtual();
  const tipo = textoObrigatorio(formData, "tipo") as NovaConta["tipo"];
  const dados: NovaConta = {
    nome: textoObrigatorio(formData, "nome"),
    tipo,
    saldo_inicial: numeroObrigatorio(formData, "saldo_inicial"),
  };

  if (tipo === "cartao_credito") {
    dados.limite = numeroObrigatorio(formData, "limite");
    dados.dia_fechamento = numeroObrigatorio(formData, "dia_fechamento");
    dados.dia_vencimento = numeroObrigatorio(formData, "dia_vencimento");
  }

  try {
    await fonteDados.criarConta(dados, sessao?.access_token);
  } catch (erro) {
    if (erro instanceof ErroApi && (erro.status === 401 || erro.status === 403)) {
      redirect("/login");
    }
    return {
      erro: erro instanceof Error ? erro.message : "Não foi possível criar a conta.",
    };
  }

  revalidatePath("/contas");
  redirect("/contas");
}
