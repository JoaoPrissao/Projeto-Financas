"use client";

import type { FormEvent } from "react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { fonteDados as fonteDadosPadrao } from "@/lib/fontes-dados";
import type { FonteDados } from "@/lib/fontes-dados";

type FormularioLoginProps = {
  fonteDados?: FonteDados;
  onLoginSucesso?: () => void;
};

function salvarSessaoLocal(sessao: Awaited<ReturnType<FonteDados["login"]>>) {
  window.localStorage.setItem("financas.tokens", JSON.stringify(sessao.tokens));
  window.localStorage.setItem("financas.usuario", JSON.stringify(sessao.usuario));
}

export function FormularioLogin({
  fonteDados = fonteDadosPadrao,
  onLoginSucesso,
}: FormularioLoginProps) {
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(false);

  async function autenticar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    setErro(null);

    if (!email.trim() || !senha) {
      setErro("Informe email e senha.");
      return;
    }

    setCarregando(true);
    try {
      const sessao = await fonteDados.login({ email, senha });
      salvarSessaoLocal(sessao);

      if (onLoginSucesso) {
        onLoginSucesso();
      } else {
        window.location.assign("/dashboard");
      }
    } catch (error) {
      setErro(error instanceof Error ? error.message : "Nao foi possivel entrar.");
    } finally {
      setCarregando(false);
    }
  }

  return (
    <form className="mt-6 space-y-4" onSubmit={autenticar}>
      <div className="space-y-2">
        <Label htmlFor="email-login">Email</Label>
        <Input
          id="email-login"
          type="email"
          value={email}
          onChange={(evento) => setEmail(evento.target.value)}
          placeholder="joao@email.com"
          autoComplete="email"
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="senha-login">Senha</Label>
        <Input
          id="senha-login"
          type="password"
          value={senha}
          onChange={(evento) => setSenha(evento.target.value)}
          placeholder="Sua senha"
          autoComplete="current-password"
        />
      </div>

      {erro ? (
        <p className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {erro}
        </p>
      ) : null}

      <Button type="submit" className="h-10 w-full" disabled={carregando}>
        {carregando ? "Entrando..." : "Entrar"}
      </Button>
    </form>
  );
}
