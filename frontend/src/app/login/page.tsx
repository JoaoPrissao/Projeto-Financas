import { FormularioLogin } from "@/components/auth/formulario-login";

type LoginPageProps = {
  searchParams?: Promise<{
    sessao?: string;
  }>;
};

export default async function LoginPage({ searchParams }: LoginPageProps = {}) {
  const parametros = await searchParams;
  const sessaoExpirada = parametros?.sessao === "expirada";

  return (
    <main className="grid min-h-screen bg-background text-foreground lg:grid-cols-[1fr_480px]">
      <section className="hidden border-r border-border bg-sidebar p-10 lg:flex lg:flex-col lg:justify-between">
        <div>
          <p className="text-xl font-semibold tracking-tight">
            Projeto Finanças<span className="text-primary">.</span>
          </p>
          <div className="mt-16 max-w-xl">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-primary">
              Grafite enterprise
            </p>
            <h1 className="mt-4 text-5xl font-semibold leading-tight tracking-tight">
              Controle financeiro com cara de painel operacional.
            </h1>
            <p className="mt-5 max-w-md text-base leading-7 text-muted-foreground">
              Superfícies sólidas, números em mono e um único sinal âmbar para
              ações importantes.
            </p>
          </div>
        </div>
        <div className="grid grid-cols-3 gap-3">
          {["#151619", "#1C1E22", "#E4A93F"].map((cor) => (
            <div key={cor} className="rounded-xl border border-border bg-card p-4">
              <div className="h-10 rounded-md" style={{ backgroundColor: cor }} />
              <p className="mt-3 font-mono text-xs text-muted-foreground">{cor}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="flex items-center justify-center px-4 py-10">
        <div className="w-full max-w-md rounded-xl border border-border bg-card p-6">
          <p className="text-sm font-semibold text-muted-foreground">
            Projeto Finanças<span className="text-primary">.</span>
          </p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight">
            Entrar na sua conta
          </h1>
          {sessaoExpirada ? (
            <p className="mt-4 rounded-md border border-primary/30 bg-primary/10 px-3 py-2 text-sm text-foreground">
              Sua sessão expirou. Entre novamente.
            </p>
          ) : null}
          <FormularioLogin />
        </div>
      </section>
    </main>
  );
}
