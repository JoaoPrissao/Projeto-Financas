import Link from "next/link";
import {
  BarChart3,
  Landmark,
  PieChart,
  PlusCircle,
  ReceiptText,
  Settings,
  Wallet,
  WalletCards,
} from "lucide-react";
import { BotaoSair } from "@/components/auth/botao-sair";
import { IndicadorFonte } from "@/components/layout/indicador-fonte";
import { ehModoApi } from "@/lib/fontes-dados/modo";

const itensNavegacao = [
  { href: "/dashboard", label: "Dashboard", icon: BarChart3, id: "dashboard" },
  { href: "/transacoes", label: "Transações", icon: ReceiptText, id: "transacoes" },
  { href: "/contas", label: "Contas", icon: Wallet, id: "contas" },
  { href: "/relatorios", label: "Relatórios", icon: PieChart, id: "relatorios" },
  {
    href: "/transacoes/nova",
    label: "Nova transação",
    icon: PlusCircle,
    id: "nova-transacao",
  },
  { href: "/orcamentos", label: "Orçamentos", icon: WalletCards, id: "orcamentos" },
  { href: "/configuracoes", label: "Configurações", icon: Settings, id: "configuracoes" },
];

type RotaAtiva =
  | "dashboard"
  | "transacoes"
  | "contas"
  | "relatorios"
  | "nova-transacao"
  | "orcamentos"
  | "configuracoes";

export function AppShell({
  children,
  ativo,
}: {
  children: React.ReactNode;
  ativo: RotaAtiva;
}) {
  const itensMobile = [
    ...itensNavegacao.filter((item) => item.id === ativo),
    ...itensNavegacao.filter((item) => item.id !== ativo),
  ];
  const exibirAvisoDemo = !ehModoApi();

  return (
    <div className="min-h-screen bg-background text-foreground">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 border-r border-sidebar-border bg-sidebar px-3 py-4 lg:flex lg:flex-col">
        <Link
          href="/dashboard"
          className="mb-6 flex items-center gap-3 rounded-lg px-3 py-2"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-sidebar-border bg-card text-primary">
            <Landmark className="h-4 w-4" />
          </span>
          <span className="text-lg font-semibold tracking-tight">
            Projeto Finanças<span className="text-primary">.</span>
          </span>
        </Link>

        <nav className="space-y-1">
          <p className="px-3 pb-2 text-[11px] font-bold uppercase tracking-[0.16em] text-muted-foreground">
            Operação
          </p>
          {itensNavegacao.map((item) => {
            const Icone = item.icon;
            const estaAtivo = item.id === ativo;
            return (
              <Link
                key={item.id}
                href={item.href}
                aria-current={estaAtivo ? "page" : undefined}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  estaAtivo
                    ? "bg-sidebar-accent text-sidebar-accent-foreground shadow-[inset_3px_0_0_var(--primary)]"
                    : "text-muted-foreground hover:bg-sidebar-accent hover:text-foreground"
                }`}
              >
                <Icone className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        {exibirAvisoDemo ? (
          <div className="mt-auto rounded-xl border border-primary/30 bg-primary/5 p-4">
            <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-primary">
              Ambiente demo
            </p>
            <p className="mt-2 text-sm leading-5 text-muted-foreground">
              Dados de exemplo. Configure a API para dados reais.
            </p>
          </div>
        ) : null}
        <div className="mt-3">
          <BotaoSair />
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-10 border-b border-border bg-background/95 px-4 py-4 lg:px-8">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center justify-between gap-3 lg:hidden">
              <Link href="/dashboard" className="font-semibold tracking-tight">
                Projeto Finanças<span className="text-primary">.</span>
              </Link>
              <BotaoSair variante="cabecalho" />
            </div>
            <nav className="scrollbar-none flex min-w-0 gap-2 overflow-x-auto pb-1 lg:hidden">
              {itensMobile.map((item) => {
                const Icone = item.icon;
                const estaAtivo = item.id === ativo;
                return (
                  <Link
                    key={item.id}
                    href={item.href}
                    className={`inline-flex shrink-0 items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium transition-colors ${
                      estaAtivo
                        ? "border-primary bg-primary text-primary-foreground"
                        : "border-border bg-card text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    <Icone className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
            <div className="hidden items-center gap-3 sm:ml-auto lg:flex">
              <IndicadorFonte />
              <Link
                href="/transacoes/nova"
                className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90"
              >
                <PlusCircle className="h-4 w-4" />
                Nova transação
              </Link>
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
