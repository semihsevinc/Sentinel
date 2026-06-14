import React from "react";
import { fmtUsd, fmtPct } from "@/lib/apiClient";
import { TID } from "@/constants/testIds/dashboard";
import { CurrencyBtc, CurrencyEth, Coin, ArrowUpRight, ArrowDownRight } from "@phosphor-icons/react";

const iconFor = (pair) => {
  if (pair.startsWith("BTC")) return CurrencyBtc;
  if (pair.startsWith("ETH")) return CurrencyEth;
  if (pair.startsWith("GOLD")) return Coin;
  return Coin;
};

export default function LivePrices({ prices, onPick }) {
  const entries = Object.entries(prices || {});
  return (
    <div className="terminal-card">
      <div className="px-5 py-3 border-b border-[var(--border)] flex items-center justify-between">
        <div className="overline">Live Market</div>
        <span className="text-[10px] tracking-[0.2em] text-[var(--text-muted)]">SPOT / USD</span>
      </div>
      <div
        className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6"
        data-testid={TID.livePricesGrid}
      >
        {entries.length === 0 && (
          <div className="col-span-full p-6 text-center text-[var(--text-muted)] text-sm">
            Loading market data…
          </div>
        )}
        {entries.map(([pair, info]) => {
          const Icon = iconFor(pair);
          const up = (info.change_24h || 0) >= 0;
          return (
            <button
              key={pair}
              onClick={() => onPick && onPick(pair)}
              data-testid={TID.priceCell(pair)}
              className="text-left p-4 border-r border-b border-[var(--border)] hover:bg-[var(--surface-hover)] transition-colors group"
            >
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <Icon size={14} weight="bold" className={pair === "GOLD/USD" ? "text-[var(--gold)]" : "text-[var(--crypto)]"} />
                  <span className="font-display text-[11px] tracking-[0.15em] font-bold text-[var(--text-secondary)] group-hover:text-white">
                    {pair}
                  </span>
                </div>
                {up ? <ArrowUpRight size={14} className="text-[var(--buy)]" weight="bold" />
                    : <ArrowDownRight size={14} className="text-[var(--sell)]" weight="bold" />}
              </div>
              <div className="font-mono text-lg font-bold tabular">{fmtUsd(info.price)}</div>
              <div className={`font-mono text-xs mt-1 tabular ${up ? "text-[var(--buy)]" : "text-[var(--sell)]"}`}>
                {fmtPct(info.change_24h || 0)} <span className="text-[var(--text-muted)]">24H</span>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
