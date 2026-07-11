import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FormularioLogin } from "./formulario-login";

describe("FormularioLogin", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("valida campos obrigatorios antes de chamar a API", async () => {
    const fetchSpy = vi.spyOn(global, "fetch");
    render(<FormularioLogin onLoginSucesso={vi.fn()} />);

    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(fetchSpy).not.toHaveBeenCalled();
    expect(screen.getByText("Informe email e senha.")).toBeInTheDocument();
  });

  it("autentica via /api/auth/login e notifica sucesso", async () => {
    const onLoginSucesso = vi.fn();
    vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );

    render(<FormularioLogin onLoginSucesso={onLoginSucesso} />);

    await userEvent.type(screen.getByLabelText("Email"), "joao@email.com");
    await userEvent.type(screen.getByLabelText("Senha"), "senha-forte-123");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    await waitFor(() => expect(onLoginSucesso).toHaveBeenCalledOnce());
    expect(global.fetch).toHaveBeenCalledWith(
      "/api/auth/login",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("mostra o erro retornado pela API em falha 401", async () => {
    vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ erro: "Email ou senha invalidos." }), {
        status: 401,
      }),
    );

    render(<FormularioLogin onLoginSucesso={vi.fn()} />);

    await userEvent.type(screen.getByLabelText("Email"), "joao@email.com");
    await userEvent.type(screen.getByLabelText("Senha"), "senha-errada");
    await userEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(
      await screen.findByText("Email ou senha invalidos."),
    ).toBeInTheDocument();
  });
});
