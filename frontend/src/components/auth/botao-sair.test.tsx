import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BotaoSair } from "./botao-sair";

describe("BotaoSair", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("faz POST em /api/auth/logout e sinaliza saida", async () => {
    const onSaiu = vi.fn();
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );

    render(<BotaoSair onSaiu={onSaiu} />);
    await userEvent.click(screen.getByRole("button", { name: "Sair" }));

    expect(fetchSpy).toHaveBeenCalledWith(
      "/api/auth/logout",
      expect.objectContaining({ method: "POST" }),
    );
    expect(onSaiu).toHaveBeenCalledOnce();
  });

  it("na variante cabecalho exibe botao Sair, faz POST em /api/auth/logout e chama onSaiu", async () => {
    const onSaiu = vi.fn();
    const fetchSpy = vi.spyOn(global, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );

    render(<BotaoSair variante="cabecalho" onSaiu={onSaiu} />);
    const botao = screen.getByRole("button", { name: "Sair" });
    expect(botao).toBeInTheDocument();

    await userEvent.click(botao);

    expect(fetchSpy).toHaveBeenCalledWith(
      "/api/auth/logout",
      expect.objectContaining({ method: "POST" }),
    );
    expect(onSaiu).toHaveBeenCalledOnce();
  });
});
