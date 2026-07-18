import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "./app-shell";

describe("AppShell", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("exibe item de navegacao para contas", () => {
    render(
      <AppShell ativo="contas">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(screen.getAllByRole("link", { name: /contas/i })[0]).toHaveAttribute(
      "href",
      "/contas",
    );
  });

  it("exibe badge api e oculta box de ambiente demo em modo api", () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(
      <AppShell ativo="dashboard">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(screen.getByText("api")).toBeVisible();
    expect(screen.queryByText(/Ambiente demo/i)).not.toBeInTheDocument();
  });

  it("exibe box de ambiente demo em modo mock", () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "mock");

    render(
      <AppShell ativo="dashboard">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(screen.getByText("demo")).toBeVisible();
    expect(screen.getByText(/Ambiente demo/i)).toBeVisible();
    expect(screen.getByText(/Dados de exemplo/i)).toBeVisible();
  });

  it("exibe item de navegacao para configuracoes", () => {
    render(
      <AppShell ativo="configuracoes">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(
      screen.getAllByRole("link", { name: /configuracoes/i })[0],
    ).toHaveAttribute("href", "/configuracoes");
  });
});
