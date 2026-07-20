"use client";

import Link from "next/link";
import type { ComponentProps } from "react";
import {
  useActionState,
  useCallback,
  useEffect,
  useState,
  useTransition,
} from "react";
import {
  desparearWhatsappAction,
  gerarCodigoPareamentoAction,
  verificarStatusCanalAction,
  type EstadoGerarCodigo,
} from "@/app/configuracoes/actions";
import type { CanalWhatsapp, CodigoPareamento, Conta } from "@/types/financeiro";

const INTERVALO_POLLING_MS = 4000;
const estadoInicialGerar: EstadoGerarCodigo = {};

type Fase = "desconectado" | "codigo_gerado" | "codigo_expirado" | "conectado";

type Props = {
  statusInicial: CanalWhatsapp;
  contas: Conta[];
  numeroBot?: string;
};

export function mascararTelefone(telefone: string): string {
  const digitos = telefone.replace(/\D/g, "");
  if (digitos.length <= 6) {
    return telefone;
  }
  const inicio = digitos.slice(0, 4);
  const fim = digitos.slice(-2);
  const meio = "*".repeat(digitos.length - 6);
  return `+${inicio} ${meio}${fim}`;
}

function nomeDaConta(contas: Conta[], contaId?: string): string {
  if (!contaId) {
    return "conta padrão";
  }
  return contas.find((conta) => conta.id === contaId)?.nome ?? "conta removida";
}

function BotaoPrimario(props: ComponentProps<"button">) {
  return (
    <button
      {...props}
      className="justify-self-start rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-60"
    />
  );
}

export function ConectarWhatsapp({ statusInicial, contas, numeroBot }: Props) {
  const [canal, setCanal] = useState<CanalWhatsapp>(statusInicial);
  const [fase, setFase] = useState<Fase>(
    statusInicial.conectado ? "conectado" : "desconectado",
  );
  // Elevado ao pai para sobreviver à remontagem de <Desconectado> quando o
  // código é gerado e depois expira — senão o select voltaria à 1ª conta.
  const [contaSelecionadaId, setContaSelecionadaId] = useState<string | undefined>(
    () => contas[0]?.id,
  );
  const [estadoGerar, gerarAction, gerando] = useActionState(
    gerarCodigoPareamentoAction,
    estadoInicialGerar,
  );
  const codigo = estadoGerar.codigo;

  useEffect(() => {
    if (codigo) {
      setFase("codigo_gerado");
    }
  }, [codigo]);

  const aoConectar = useCallback((novoCanal: CanalWhatsapp) => {
    setCanal(novoCanal);
    setFase("conectado");
  }, []);

  const aoExpirar = useCallback(() => setFase("codigo_expirado"), []);

  const aoDesparear = useCallback(() => {
    setCanal({ conectado: false });
    setFase("desconectado");
  }, []);

  return (
    <section className="rounded-xl border border-border bg-card p-5 sm:p-6">
      <header className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold tracking-tight">Conectar WhatsApp</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Registre gastos mandando mensagem no WhatsApp.
          </p>
        </div>
        {fase === "conectado" ? (
          <span className="inline-flex shrink-0 items-center gap-2 rounded-full border border-primary/30 bg-primary/5 px-3 py-1 text-xs font-bold text-primary">
            <span className="h-2 w-2 rounded-full bg-primary" aria-hidden="true" />
            Conectado
          </span>
        ) : null}
      </header>

      <div className="mt-5">
        {fase === "desconectado" || fase === "codigo_expirado" ? (
          <Desconectado
            contas={contas}
            contaSelecionadaId={contaSelecionadaId}
            aoSelecionarConta={setContaSelecionadaId}
            gerarAction={gerarAction}
            gerando={gerando}
            erro={estadoGerar.erro}
            expirado={fase === "codigo_expirado"}
          />
        ) : null}

        {fase === "codigo_gerado" && codigo ? (
          <CodigoGerado
            codigo={codigo}
            numeroBot={numeroBot}
            aoConectar={aoConectar}
            aoExpirar={aoExpirar}
          />
        ) : null}

        {fase === "conectado" ? (
          <Conectado canal={canal} contas={contas} aoDesparear={aoDesparear} />
        ) : null}
      </div>
    </section>
  );
}

function Desconectado({
  contas,
  contaSelecionadaId,
  aoSelecionarConta,
  gerarAction,
  gerando,
  erro,
  expirado,
}: {
  contas: Conta[];
  contaSelecionadaId?: string;
  aoSelecionarConta: (contaId: string) => void;
  gerarAction: (formData: FormData) => void;
  gerando: boolean;
  erro?: string;
  expirado?: boolean;
}) {
  if (contas.length === 0) {
    return (
      <div className="rounded-lg border border-border bg-secondary/40 p-4 text-sm text-muted-foreground">
        Crie uma conta antes de conectar o WhatsApp.{" "}
        <Link href="/contas" className="font-semibold text-primary hover:underline">
          Ir para Contas
        </Link>
      </div>
    );
  }

  return (
    <form action={gerarAction} className="grid gap-4">
      {expirado ? (
        <p className="text-sm font-medium text-[#DE7160]">
          ⚠ O código expirou sem conectar. Gere um novo.
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          Gere um código e envie pelo WhatsApp do bot para ligar seu número a esta
          conta.
        </p>
      )}

      <label className="grid gap-2" htmlFor="conta-padrao-whatsapp">
        <span className="text-sm font-semibold">Lançamentos entram na conta</span>
        <select
          id="conta-padrao-whatsapp"
          name="conta_padrao_id"
          value={contaSelecionadaId ?? ""}
          onChange={(evento) => aoSelecionarConta(evento.target.value)}
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
        >
          {contas.map((conta) => (
            <option key={conta.id} value={conta.id}>
              {conta.nome}
            </option>
          ))}
        </select>
      </label>

      {erro ? (
        <p
          role="alert"
          className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm font-medium text-destructive"
        >
          {erro}
        </p>
      ) : null}

      <BotaoPrimario type="submit" disabled={gerando}>
        {gerando ? "Gerando..." : "Gerar código"}
      </BotaoPrimario>
    </form>
  );
}

export function CodigoGerado({
  codigo,
  numeroBot,
  aoConectar,
  aoExpirar,
}: {
  codigo: CodigoPareamento;
  numeroBot?: string;
  aoConectar: (canal: CanalWhatsapp) => void;
  aoExpirar: () => void;
}) {
  const [restanteMs, setRestanteMs] = useState(() =>
    Math.max(0, new Date(codigo.expira_em).getTime() - Date.now()),
  );

  useEffect(() => {
    const alvo = new Date(codigo.expira_em).getTime();
    const tick = () => {
      const restante = Math.max(0, alvo - Date.now());
      setRestanteMs(restante);
      if (restante <= 0) {
        aoExpirar();
      }
    };
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [codigo.expira_em, aoExpirar]);

  useEffect(() => {
    let ativo = true;
    const verificar = async () => {
      if (typeof document !== "undefined" && document.visibilityState === "hidden") {
        return;
      }
      try {
        const canal = await verificarStatusCanalAction();
        if (ativo && canal.conectado && canal.ativo) {
          aoConectar(canal);
        }
      } catch {
        // Erro transitório: ignora este tick e tenta no próximo.
      }
    };
    verificar();
    const timer = setInterval(verificar, INTERVALO_POLLING_MS);
    const aoVoltar = () => {
      if (document.visibilityState === "visible") {
        verificar();
      }
    };
    document.addEventListener("visibilitychange", aoVoltar);
    return () => {
      ativo = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", aoVoltar);
    };
  }, [aoConectar]);

  const minutos = Math.floor(restanteMs / 60000);
  const segundos = Math.floor((restanteMs % 60000) / 1000);
  const tempo = `${minutos}:${String(segundos).padStart(2, "0")}`;
  const numeroDigitos = numeroBot?.replace(/\D/g, "");

  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted-foreground">
        Envie este código no WhatsApp do bot:
      </p>
      <p
        className="text-center font-mono text-4xl font-bold tracking-[0.3em]"
        aria-label={`Código ${codigo.codigo}`}
      >
        {codigo.codigo}
      </p>
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="text-muted-foreground">⏱ expira em {tempo}</span>
        <span className="inline-flex items-center gap-2 text-primary" role="status">
          <span
            className="h-2 w-2 animate-pulse rounded-full bg-primary"
            aria-hidden="true"
          />
          aguardando conexão…
        </span>
      </div>
      {numeroDigitos ? (
        <a
          href={`https://wa.me/${numeroDigitos}?text=${encodeURIComponent(codigo.codigo)}`}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex justify-center rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90"
        >
          Abrir conversa
        </a>
      ) : (
        <p className="text-sm text-muted-foreground">
          Envie no WhatsApp do assistente.
        </p>
      )}
    </div>
  );
}

export function Conectado({
  canal,
  contas,
  aoDesparear,
}: {
  canal: CanalWhatsapp;
  contas: Conta[];
  aoDesparear: () => void;
}) {
  const [confirmando, setConfirmando] = useState(false);
  const [pendente, iniciarTransicao] = useTransition();

  const desparear = () => {
    iniciarTransicao(async () => {
      await desparearWhatsappAction();
      aoDesparear();
    });
  };

  return (
    <div className="grid gap-4">
      <dl className="grid gap-2 text-sm">
        <div className="flex items-center justify-between gap-3">
          <dt className="text-muted-foreground">Número</dt>
          <dd className="font-mono">
            {canal.telefone ? mascararTelefone(canal.telefone) : "—"}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-3">
          <dt className="text-muted-foreground">Lançamentos entram em</dt>
          <dd className="font-semibold">
            {nomeDaConta(contas, canal.conta_padrao_id)}
          </dd>
        </div>
      </dl>

      {confirmando ? (
        <div className="grid gap-3 rounded-lg border border-[#DE7160]/35 bg-[#DE7160]/5 p-4">
          <p className="text-sm">
            Desconectar? Você para de registrar por mensagem até parear de novo.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setConfirmando(false)}
              className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-secondary"
            >
              Cancelar
            </button>
            <button
              type="button"
              onClick={desparear}
              disabled={pendente}
              className="rounded-lg bg-[#DE7160] px-4 py-2 text-sm font-bold text-white transition-opacity hover:opacity-90 disabled:opacity-60"
            >
              {pendente ? "Desconectando..." : "Sim, desconectar"}
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setConfirmando(true)}
          className="justify-self-start rounded-lg border border-border px-4 py-2 text-sm font-semibold hover:bg-secondary"
        >
          Desconectar
        </button>
      )}
    </div>
  );
}
