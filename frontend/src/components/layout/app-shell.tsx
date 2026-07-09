import Link from "next/link";
import { BarChart3, PlusCircle, ReceiptText } from "lucide-react";

const itensNavegacao = [
  { href: "/dashboard", label: "Dashboard", icon: BarChart3 },
  { href: "/transacoes", label: "Historico", icon: ReceiptText },
  { href: "/transacoes/nova", label: "Nova transacao", icon: PlusCircle },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-card">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-4 sm:flex-row sm:items-center sm:justify-between">
          <Link href="/dashboard" className="font-semibold tracking-normal">
            Projeto Financas
          </Link>
          <nav className="flex flex-wrap gap-2">
            {itensNavegacao.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
              >
                <item.icon className="h-4 w-4" />
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">{children}</main>
    </div>
  );
}
