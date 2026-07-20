import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Conta } from "@/types/financeiro";
import {
  desparearWhatsappAction,
  gerarCodigoPareamentoAction,
  verificarStatusCanalAction,
} from "@/app/configuracoes/actions";
import {
  CodigoGerado,
  Conectado,
  ConectarWhatsapp,
  mascararTelefone,
} from "./conectar-whatsapp";

vi.mock("@/app/configuracoes/actions", () => ({
  gerarCodigoPareamentoAction: vi.fn(),
  verificarStatusCanalAction: vi.fn(),
  desparearWhatsappAction: vi.fn(),
}));

const contaCorrente: Conta = {
  id: "conta-corrente",
  nome: "Conta corrente",
  tipo: "corrente",
  saldo: 0,
  limite: null,
  dia_fechamento: null,
  dia_vencimento: null,
  ativo: true,
};

afterEach(() => {
  vi.clearAllMocks();
  vi.useRealTimers();
});

describe("mascararTelefone", () => {
  it("mascara o miolo preservando inicio e fim", () => {
    expect(mascararTelefone("5511998887789")).toBe("+5511 *******89");
  });
});

describe("ConectarWhatsapp", () => {
  it("mostra o estado conectado com telefone mascarado e a conta", () => {
    render(
      <ConectarWhatsapp
        statusInicial={{
          conectado: true,
          telefone: "5511998887789",
          conta_padrao_id: "conta-corrente",
          ativo: true,
        }}
        contas={[contaCorrente]}
      />,
    );

    expect(screen.getByText("Conectado")).toBeVisible();
    expect(screen.getByText("+5511 *******89")).toBeVisible();
    expect(screen.getByText("Conta corrente")).toBeVisible();
  });

  it("mostra o select e o botao gerar quando desconectado", () => {
    render(
      <ConectarWhatsapp
        statusInicial={{ conectado: false }}
        contas={[contaCorrente]}
      />,
    );

    expect(
      screen.getByLabelText("Lançamentos entram na conta"),
    ).toHaveAttribute("name", "conta_padrao_id");
    expect(
      screen.getByRole("button", { name: /Gerar código/i }),
    ).toBeVisible();
  });

  it("orienta criar conta quando nao ha contas", () => {
    render(
      <ConectarWhatsapp statusInicial={{ conectado: false }} contas={[]} />,
    );

    expect(screen.getByRole("link", { name: /Contas/i })).toHaveAttribute(
      "href",
      "/contas",
    );
    expect(
      screen.queryByRole("button", { name: /Gerar código/i }),
    ).toBeNull();
  });

  it("preserva a conta escolhida quando o codigo expira", async () => {
    const user = userEvent.setup();
    const contaPoupanca: Conta = {
      ...contaCorrente,
      id: "conta-poupanca",
      nome: "Poupança",
    };
    vi.mocked(verificarStatusCanalAction).mockResolvedValue({
      conectado: false,
    });
    vi.mocked(gerarCodigoPareamentoAction).mockResolvedValue({
      codigo: {
        codigo: "483920",
        expira_em: new Date(Date.now() - 1000).toISOString(),
      },
    });

    render(
      <ConectarWhatsapp
        statusInicial={{ conectado: false }}
        contas={[contaCorrente, contaPoupanca]}
      />,
    );

    await user.selectOptions(
      screen.getByLabelText("Lançamentos entram na conta"),
      "conta-poupanca",
    );
    await user.click(screen.getByRole("button", { name: /Gerar código/i }));

    // O código já nasce expirado: a UI volta ao estado desconectado.
    await screen.findByText(/O código expirou/i);

    expect(screen.getByLabelText("Lançamentos entram na conta")).toHaveValue(
      "conta-poupanca",
    );
  });
});

describe("CodigoGerado", () => {
  it("mostra o codigo e o link de abrir conversa quando ha numero do bot", () => {
    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 600000).toISOString(),
        }}
        numeroBot="5511900000000"
        aoConectar={() => {}}
        aoExpirar={() => {}}
      />,
    );

    expect(screen.getByLabelText("Código 483920")).toBeVisible();
    const link = screen.getByRole("link", { name: /Abrir conversa/i });
    expect(link.getAttribute("href")).toContain("wa.me/5511900000000");
  });

  it("mostra instrucao generica quando nao ha numero do bot", () => {
    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 600000).toISOString(),
        }}
        aoConectar={() => {}}
        aoExpirar={() => {}}
      />,
    );

    expect(screen.getByText(/WhatsApp do assistente/i)).toBeVisible();
    expect(screen.queryByRole("link", { name: /Abrir conversa/i })).toBeNull();
  });

  it("detecta a conexao pelo polling e chama aoConectar", async () => {
    vi.useFakeTimers();
    const aoConectar = vi.fn();
    vi.mocked(verificarStatusCanalAction)
      .mockResolvedValueOnce({ conectado: false })
      .mockResolvedValue({
        conectado: true,
        telefone: "5511998887789",
        conta_padrao_id: "conta-corrente",
        ativo: true,
      });

    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 600000).toISOString(),
        }}
        aoConectar={aoConectar}
        aoExpirar={() => {}}
      />,
    );

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(aoConectar).not.toHaveBeenCalled();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4000);
    });
    expect(aoConectar).toHaveBeenCalledWith(
      expect.objectContaining({ conectado: true, ativo: true }),
    );
  });

  it("chama aoExpirar quando o codigo vence", async () => {
    vi.useFakeTimers();
    const aoExpirar = vi.fn();
    vi.mocked(verificarStatusCanalAction).mockResolvedValue({ conectado: false });

    render(
      <CodigoGerado
        codigo={{
          codigo: "483920",
          expira_em: new Date(Date.now() + 2000).toISOString(),
        }}
        aoConectar={() => {}}
        aoExpirar={aoExpirar}
      />,
    );

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500);
    });
    expect(aoExpirar).toHaveBeenCalled();
  });
});

describe("Conectado", () => {
  it("despareia apos confirmar", async () => {
    vi.mocked(desparearWhatsappAction).mockResolvedValue();
    const aoDesparear = vi.fn();
    const user = userEvent.setup();

    render(
      <Conectado
        canal={{
          conectado: true,
          telefone: "5511998887789",
          conta_padrao_id: "conta-corrente",
          ativo: true,
        }}
        contas={[contaCorrente]}
        aoDesparear={aoDesparear}
      />,
    );

    await user.click(screen.getByRole("button", { name: /^Desconectar$/i }));
    await user.click(screen.getByRole("button", { name: /Sim, desconectar/i }));

    expect(desparearWhatsappAction).toHaveBeenCalled();
    await waitFor(() => expect(aoDesparear).toHaveBeenCalled());
  });
});
