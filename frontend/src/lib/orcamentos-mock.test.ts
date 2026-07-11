import { describe, expect, it } from "vitest";
import {
  calcularDisponivelOrcamento,
  calcularPercentualOrcamento,
  obterStatusOrcamento,
} from "./orcamentos-mock";

describe("orcamentos mockados", () => {
  it("calcula percentual usado e valor disponivel", () => {
    const orcamento = { limite: 1000, usado: 625 };

    expect(calcularPercentualOrcamento(orcamento)).toBe(63);
    expect(calcularDisponivelOrcamento(orcamento)).toBe(375);
  });

  it("classifica status por faixa de uso", () => {
    expect(obterStatusOrcamento(60)).toBe("saudavel");
    expect(obterStatusOrcamento(75)).toBe("atencao");
    expect(obterStatusOrcamento(90)).toBe("critico");
  });
});
