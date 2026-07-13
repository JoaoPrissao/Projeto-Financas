import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import LoginPage from "./page";

describe("LoginPage", () => {
  it("exibe aviso discreto quando a sessao expirou", async () => {
    render(
      await LoginPage({
        searchParams: Promise.resolve({ sessao: "expirada" }),
      }),
    );

    expect(screen.getByText("Sua sessão expirou. Entre novamente.")).toBeVisible();
  });

  it("nao exibe aviso de sessao expirada sem o parametro", async () => {
    render(
      await LoginPage({
        searchParams: Promise.resolve({}),
      }),
    );

    expect(
      screen.queryByText("Sua sessão expirou. Entre novamente."),
    ).not.toBeInTheDocument();
  });
});
