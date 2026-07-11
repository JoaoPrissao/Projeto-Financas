import { FormularioLogin } from "@/components/auth/formulario-login";

export default function LoginPage() {
  return (
    <main className="grid min-h-screen bg-background text-foreground lg:grid-cols-[1fr_480px]">
      <section className="hidden border-r border-border bg-sidebar p-10 lg:flex lg:flex-col lg:justify-between">
        <div>
          <p className="text-xl font-semibold tracking-tight">
            Projeto Financas<span className="text-primary">.</span>
          </p>
          <div className="mt-16 max-w-xl">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-primary">
              Grafite enterprise
            </p>
            <h1 className="mt-4 text-5xl font-semibold leading-tight tracking-tight">
              Controle financeiro com cara de painel operacional.
            </h1>
            <p className="mt-5 max-w-md text-base leading-7 text-muted-foreground">
              Superficies solidas, numeros em mono e um unico sinal ambar para
              acoes importantes.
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
            Projeto Financas<span className="text-primary">.</span>
          </p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight">
            Entrar na sua conta
          </h1>
          <FormularioLogin />
        </div>
      </section>
    </main>
  );
}
