import React, { useState, useEffect, useMemo } from "react";
import { TID } from "@/constants/testIds/dashboard";
import { Plus, X, Check } from "@phosphor-icons/react";
import { toast } from "sonner";

const PAIRS = [
  "BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT",
  "ADA/USDT", "DOGE/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
  "POL/USDT", "LTC/USDT",
  "ARB/USDT", "ATH/USDT", "ATOM/USDT", "BEAM/USDT", "ENA/USDT",
  "EOS/USDT", "ERA/USDT", "FIDA/USDT", "MORPHO/USDT", "PAXG/USDT",
  "PUMP/USDT", "PYTH/USDT", "RAY/USDT", "SKY/USDT", "TRUMP/USDT",
  "WCT/USDT", "WIF/USDT", "WLD/USDT", "XAUT/USDT",
  "GOLD/USD",
];

export default function AssetForm({ onSubmit, editing, onCancelEdit }) {
  const empty = useMemo(() => ({
    pair: "BTC/USDT", amount: "", buy_price: "", status: "ACTIVE", sell_price: "", note: "",
  }), []);
  const [form, setForm] = useState(empty);

  useEffect(() => {
    if (editing) {
      setForm({
        pair: editing.pair,
        amount: String(editing.amount),
        buy_price: String(editing.buy_price),
        status: editing.status,
        sell_price: editing.sell_price != null ? String(editing.sell_price) : "",
        note: editing.note || "",
      });
    } else {
      setForm(empty);
    }
  }, [editing, empty]);

  const update = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.amount || !form.buy_price) {
      toast.error("Amount and buy price are required");
      return;
    }
    if (form.status === "CLOSED" && !form.sell_price) {
      toast.error("Sell price required when status is CLOSED");
      return;
    }
    const payload = {
      pair: form.pair,
      amount: parseFloat(form.amount),
      buy_price: parseFloat(form.buy_price),
      status: form.status,
      sell_price: form.status === "CLOSED" ? parseFloat(form.sell_price) : null,
      note: form.note,
    };
    try {
      await onSubmit(payload);
      setForm(empty);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Failed to save");
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      data-testid={TID.assetForm}
      className="terminal-card p-5 space-y-4"
    >
      <div className="flex items-center justify-between">
        <div className="overline">{editing ? "Modify Position" : "Add Position"}</div>
        {editing && (
          <button
            type="button"
            data-testid={TID.cancelEditBtn}
            onClick={onCancelEdit}
            className="text-xs text-[var(--text-muted)] hover:text-[var(--sell)] flex items-center gap-1"
          >
            <X size={12} weight="bold" /> CANCEL
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <Field label="Asset Pair">
          <select
            data-testid={TID.assetPair}
            value={form.pair}
            onChange={(e) => update("pair", e.target.value)}
            className="input"
          >
            {PAIRS.map((p) => <option key={p} value={p}>{p}</option>)}
          </select>
        </Field>
        <Field label="Status">
          <div className="flex border border-[var(--border)]" data-testid={TID.assetStatus}>
            <button
              type="button"
              onClick={() => update("status", "ACTIVE")}
              className={`flex-1 py-2 text-xs font-display font-bold tracking-[0.15em] ${
                form.status === "ACTIVE" ? "bg-[var(--buy)] text-black" : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
              }`}
            >ACTIVE</button>
            <button
              type="button"
              onClick={() => update("status", "CLOSED")}
              className={`flex-1 py-2 text-xs font-display font-bold tracking-[0.15em] border-l border-[var(--border)] ${
                form.status === "CLOSED" ? "bg-[var(--sell)] text-white" : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
              }`}
            >CLOSED</button>
          </div>
        </Field>
        <Field label="Amount / Qty">
          <input
            data-testid={TID.assetAmount}
            type="number" step="any" value={form.amount}
            onChange={(e) => update("amount", e.target.value)}
            className="input" placeholder="0.00"
          />
        </Field>
        <Field label="Buy Price (USD)">
          <input
            data-testid={TID.assetBuyPrice}
            type="number" step="any" value={form.buy_price}
            onChange={(e) => update("buy_price", e.target.value)}
            className="input" placeholder="0.00"
          />
        </Field>
        {form.status === "CLOSED" && (
          <Field label="Sell Price (USD)" className="md:col-span-2">
            <input
              data-testid={TID.assetSellPrice}
              type="number" step="any" value={form.sell_price}
              onChange={(e) => update("sell_price", e.target.value)}
              className="input" placeholder="0.00"
            />
          </Field>
        )}
        <Field label="Note (optional)" className="md:col-span-2">
          <input
            data-testid={TID.assetNote}
            type="text" value={form.note}
            onChange={(e) => update("note", e.target.value)}
            className="input" placeholder="entry strategy, target..."
          />
        </Field>
      </div>

      <button
        type="submit"
        data-testid={TID.addAssetBtn}
        className="w-full py-3 bg-[var(--accent)] text-black font-display font-bold tracking-[0.2em] text-sm hover:brightness-110 transition-all flex items-center justify-center gap-2"
      >
        {editing ? <><Check size={16} weight="bold" /> UPDATE POSITION</>
                 : <><Plus size={16} weight="bold" /> ADD POSITION</>}
      </button>
    </form>
  );
}

const Field = ({ label, children, className = "" }) => (
  <label className={`flex flex-col gap-1.5 ${className}`}>
    <span className="overline">{label}</span>
    {children}
  </label>
);
