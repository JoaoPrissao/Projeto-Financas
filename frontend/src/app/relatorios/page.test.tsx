import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import RelatoriosPage from "./page";

describe("RelatoriosPage", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("exibe selo demo fixo", async () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(await RelatoriosPage());

    expect(screen.getAllByText("demo")[0]).toBeVisible();
  });

  it("nao exibe vocabulario mock em textos de usuario", async () => {
    render(await RelatoriosPage());

    expect(screen.queryByText(/mock/i)).not.toBeInTheDocument();
  });
});
