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

  it("exibe badge api só em desenvolvimento e oculta box de ambiente demo em modo api", () => {
    vi.stubEnv("NODE_ENV", "development");
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(
      <AppShell ativo="dashboard">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(screen.getByText("api")).toBeVisible();
    expect(screen.queryByText(/Ambiente demo/i)).not.toBeInTheDocument();
  });

  it("não exibe a etiqueta api fora de desenvolvimento", () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(
      <AppShell ativo="dashboard">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(screen.queryByText("api")).not.toBeInTheDocument();
    expect(screen.queryByText("demo")).not.toBeInTheDocument();
  });

  it("exibe box de ambiente demo em modo mock", () => {
    vi.stubEnv("NODE_ENV", "development");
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

  it("exibe os itens de navegação com acento", () => {
    render(
      <AppShell ativo="configuracoes">
        <div>Conteudo</div>
      </AppShell>,
    );

    expect(
      screen.getAllByRole("link", { name: /configurações/i })[0],
    ).toHaveAttribute("href", "/configuracoes");
    expect(
      screen.getAllByRole("link", { name: /relatórios/i })[0],
    ).toHaveAttribute("href", "/relatorios");
    expect(
      screen.getAllByRole("link", { name: /orçamentos/i })[0],
    ).toHaveAttribute("href", "/orcamentos");
    expect(
      screen.getAllByRole("link", { name: /transações/i })[0],
    ).toHaveAttribute("href", "/transacoes");
    expect(screen.getAllByText(/Projeto Finanças/)[0]).toBeVisible();
  });

  it("renderiza botao Sair na lateral e no cabecalho mobile", () => {
    render(
      <AppShell ativo="dashboard">
        <div>Conteudo</div>
      </AppShell>,
    );

    const botoesSair = screen.getAllByRole("button", { name: "Sair" });
    expect(botoesSair).toHaveLength(2);
    expect(botoesSair[1].closest(".lg\\:hidden")).not.toBeNull();
  });
});
