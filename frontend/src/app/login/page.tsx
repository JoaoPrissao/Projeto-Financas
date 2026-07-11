import { FormularioLogin } from "@/components/auth/formulario-login";

export default function LoginPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 py-10 text-foreground">
      <section className="w-full max-w-md rounded-lg border border-border bg-card p-6 shadow-sm">
        <p className="text-sm text-muted-foreground">Projeto Financas</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-normal">
          Entrar na sua conta
        </h1>
        <FormularioLogin />
      </section>
    </main>
  );
}
