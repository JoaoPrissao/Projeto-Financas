"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { ErroApi } from "@/lib/fontes-dados/api";
import { fonteDados } from "@/lib/fontes-dados";
import type { CanalWhatsapp, CodigoPareamento } from "@/types/financeiro";

export type EstadoGerarCodigo = {
  codigo?: CodigoPareamento;
  erro?: string;
};

function ehErroDeAuth(erro: unknown): boolean {
  return erro instanceof ErroApi && (erro.status === 401 || erro.status === 403);
}

export async function gerarCodigoPareamentoAction(
  _estadoAnterior: EstadoGerarCodigo,
  formData: FormData,
): Promise<EstadoGerarCodigo> {
  const sessao = await obterSessaoAtual();
  const contaPadraoId = String(formData.get("conta_padrao_id") ?? "").trim();
  if (!contaPadraoId) {
    return { erro: "Escolha a conta onde os lançamentos entram." };
  }

  try {
    const codigo = await fonteDados.parearWhatsapp(
      contaPadraoId,
      sessao?.access_token,
    );
    return { codigo };
  } catch (erro) {
    if (ehErroDeAuth(erro)) {
      redirect("/login");
    }
    return {
      erro:
        erro instanceof Error ? erro.message : "Não foi possível gerar o código.",
    };
  }
}

export async function verificarStatusCanalAction(): Promise<CanalWhatsapp> {
  const sessao = await obterSessaoAtual();
  try {
    return await fonteDados.obterCanalWhatsapp(sessao?.access_token);
  } catch (erro) {
    if (ehErroDeAuth(erro)) {
      redirect("/login");
    }
    throw erro;
  }
}

export async function desparearWhatsappAction(): Promise<void> {
  const sessao = await obterSessaoAtual();
  try {
    await fonteDados.desparearWhatsapp(sessao?.access_token);
  } catch (erro) {
    if (ehErroDeAuth(erro)) {
      redirect("/login");
    }
    throw erro;
  }
  revalidatePath("/configuracoes");
}
