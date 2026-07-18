import { ConectarWhatsapp } from "@/components/whatsapp/conectar-whatsapp";
import { AppShell } from "@/components/layout/app-shell";
import { comAuthOuLogin } from "@/lib/api/com-auth";
import { obterSessaoAtual } from "@/lib/auth/sessao";
import { fonteDados } from "@/lib/fontes-dados";

export default async function ConfiguracoesPage() {
  const sessao = await obterSessaoAtual();
  const [statusInicial, contas] = await comAuthOuLogin(() =>
    Promise.all([
      fonteDados.obterCanalWhatsapp(sessao?.access_token),
      fonteDados.listarContas(sessao?.access_token),
    ]),
  );
  const numeroBot = process.env.NEXT_PUBLIC_WHATSAPP_NUMERO || undefined;

  return (
    <AppShell ativo="configuracoes">
      <div className="space-y-6">
        <section>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Sistema
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight">
            Configurações
          </h1>
        </section>

        <div className="max-w-2xl">
          <ConectarWhatsapp
            statusInicial={statusInicial}
            contas={contas}
            numeroBot={numeroBot}
          />
        </div>
      </div>
    </AppShell>
  );
}
