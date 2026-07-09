"use client";

export function FormularioTransacao() {
  return (
    <form className="grid gap-5 rounded-xl border border-border bg-card p-5 sm:p-6">
      <label className="grid gap-2">
        <span className="text-sm font-semibold">Tipo</span>
        <select className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20">
          <option value="despesa">Despesa</option>
          <option value="receita">Receita</option>
        </select>
      </label>
      <label className="grid gap-2">
        <span className="text-sm font-semibold">Descricao</span>
        <input
          className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
          placeholder="Ex: Mercado"
          required
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2">
          <span className="text-sm font-semibold">Valor</span>
          <input
            type="number"
            min="0"
            step="0.01"
            className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            placeholder="0,00"
            required
          />
        </label>
        <label className="grid gap-2">
          <span className="text-sm font-semibold">Data</span>
          <input
            type="date"
            className="rounded-lg border px-3 py-2.5 font-mono outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            defaultValue="2026-07-09"
            required
          />
        </label>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2">
          <span className="text-sm font-semibold">Categoria</span>
          <input
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            placeholder="Alimentacao"
          />
        </label>
        <label className="grid gap-2">
          <span className="text-sm font-semibold">Conta</span>
          <input
            className="rounded-lg border px-3 py-2.5 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
            placeholder="Cartao principal"
          />
        </label>
      </div>
      <button
        type="submit"
        className="rounded-lg bg-primary px-4 py-2.5 text-sm font-bold text-primary-foreground transition-opacity hover:opacity-90"
      >
        Registrar transacao
      </button>
    </form>
  );
}
