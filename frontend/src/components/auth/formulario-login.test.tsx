import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fonteDadosMock } from "@/lib/fontes-dados/mock";
import { FormularioLogin } from "./formulario-login";

describe("FormularioLogin", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("valida campos obrigatorios antes de autenticar", async () => {
    const login = vi.fn(fonteDadosMock.login);

    render(
      <FormularioLogin
        fonteDados={{ ...fonteDadosMock, login }}
        onLoginSucesso={vi.fn()}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(login).not.toHaveBeenCalled();
    expect(screen.getByText("Informe email e senha.")).toBeInTheDocument();
  });

  it("autentica no mock, salva sessao e notifica sucesso", async () => {
    const onLoginSucesso = vi.fn();
    let resolverLogin: (() => void) | undefined;
    const login = vi.fn(async (credenciais) => {
      await new Promise<void>((resolve) => {
        resolverLogin = resolve;
      });
      return fonteDadosMock.login(credenciais);
    });

    render(
      <FormularioLogin
        fonteDados={{ ...fonteDadosMock, login }}
        onLoginSucesso={onLoginSucesso}
      />,
    );

    await userEvent.type(screen.getByLabelText("Email"), " joao@email.com ");
    await userEvent.type(screen.getByLabelText("Senha"), "senha-forte-123");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByText("Entrando...")).toBeInTheDocument();
    resolverLogin?.();
    await waitFor(() => expect(onLoginSucesso).toHaveBeenCalledOnce());
    expect(window.localStorage.getItem("financas.tokens")).toContain(
      "mock-access-token",
    );
  });

  it("mostra erro quando credenciais mock sao invalidas", async () => {
    render(
      <FormularioLogin fonteDados={fonteDadosMock} onLoginSucesso={vi.fn()} />,
    );

    await userEvent.type(screen.getByLabelText("Email"), "joao@email.com");
    await userEvent.type(screen.getByLabelText("Senha"), "senha-errada");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(
      await screen.findByText("Email ou senha invalidos."),
    ).toBeInTheDocument();
  });
});
