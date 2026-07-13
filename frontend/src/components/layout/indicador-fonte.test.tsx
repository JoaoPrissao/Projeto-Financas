import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IndicadorFonte } from "./indicador-fonte";

describe("IndicadorFonte", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("mostra api quando a fonte de dados e api", () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(<IndicadorFonte />);

    expect(screen.getByText("api")).toBeVisible();
  });

  it("mostra demo quando a fonte de dados e mock", () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "mock");

    render(<IndicadorFonte />);

    expect(screen.getByText("demo")).toBeVisible();
  });

  it("permite fixar o selo demo em telas de dados de exemplo", () => {
    vi.stubEnv("NEXT_PUBLIC_FONTE_DADOS", "api");

    render(<IndicadorFonte modo="mock" />);

    expect(screen.getByText("demo")).toBeVisible();
  });
});
