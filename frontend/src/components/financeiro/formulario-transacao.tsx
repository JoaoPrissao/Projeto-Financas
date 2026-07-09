"use client";

export function FormularioTransacao() {
  return (
    <form className="grid gap-4 rounded-lg border border-border bg-card p-5">
      <label className="grid gap-2">
        <span className="text-sm font-medium">Tipo</span>
        <select className="rounded-md border border-border bg-transparent px-3 py-2">
          <option value="despesa">Despesa</option>
          <option value="receita">Receita</option>
        </select>
      </label>
      <label className="grid gap-2">
        <span className="text-sm font-medium">Descricao</span>
        <input
          className="rounded-md border border-border bg-transparent px-3 py-2"
          placeholder="Ex: Mercado"
          required
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2">
          <span className="text-sm font-medium">Valor</span>
          <input
            type="number"
            min="0"
            step="0.01"
            className="rounded-md border border-border bg-transparent px-3 py-2"
            placeholder="0,00"
            required
          />
        </label>
        <label className="grid gap-2">
          <span className="text-sm font-medium">Data</span>
          <input
            type="date"
            className="rounded-md border border-border bg-transparent px-3 py-2"
            defaultValue="2026-07-09"
            required
          />
        </label>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-2">
          <span className="text-sm font-medium">Categoria</span>
          <input
            className="rounded-md border border-border bg-transparent px-3 py-2"
            placeholder="Alimentacao"
          />
        </label>
        <label className="grid gap-2">
          <span className="text-sm font-medium">Conta</span>
          <input
            className="rounded-md border border-border bg-transparent px-3 py-2"
            placeholder="Cartao principal"
          />
        </label>
      </div>
      <button
        type="submit"
        className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
      >
        Registrar transacao
      </button>
    </form>
  );
}
