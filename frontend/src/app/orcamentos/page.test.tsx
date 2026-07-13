import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import OrcamentosPage from "./page";

describe("OrcamentosPage", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("exibe selo demo fixo", async () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(await OrcamentosPage());

    expect(screen.getAllByText("demo")[0]).toBeVisible();
  });
});
