import Link from "next/link";

export default function LoginPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-10 text-foreground">
      <section className="w-full max-w-md rounded-lg border border-border bg-card p-6 shadow-sm">
        <p className="text-sm text-muted-foreground">Projeto Financas</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-normal">
          Entrar na sua conta
        </h1>
        <form className="mt-6 space-y-4">
          <label className="block space-y-2">
            <span className="text-sm font-medium">Email</span>
            <input
              type="email"
              className="w-full rounded-md border border-border bg-transparent px-3 py-2"
              placeholder="joao@email.com"
            />
          </label>
          <label className="block space-y-2">
            <span className="text-sm font-medium">Senha</span>
            <input
              type="password"
              className="w-full rounded-md border border-border bg-transparent px-3 py-2"
              placeholder="Sua senha"
            />
          </label>
          <Link
            href="/dashboard"
            className="block w-full rounded-md bg-primary px-4 py-2 text-center text-sm font-medium text-primary-foreground"
          >
            Entrar
          </Link>
        </form>
      </section>
    </main>
  );
}
