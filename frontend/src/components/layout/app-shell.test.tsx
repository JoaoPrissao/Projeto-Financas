import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AppShell } from "./app-shell";

describe("AppShell", () => {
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
});
