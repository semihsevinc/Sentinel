import React from "react";
import { fmtUsd, fmtPct, fmtNum } from "@/lib/apiClient";
import { TID } from "@/constants/testIds/dashboard";
import { PencilSimple, Trash, Sparkle } from "@phosphor-icons/react";

export default function PortfolioTable({ rows, onEdit, onDelete, onAnalyze }) {
  return (
    <div className="terminal-card overflow-hidden" data-testid={TID.portfolioTable}>
      <div className="px-5 py-3 border-b border-[var(--border)] flex items-center justify-between">
        <div className="overline">Portfolio Ledger</div>
        <span className="text-[10px] tracking-[0.2em] text-[var(--text-muted)]">{rows?.length || 0} POSITIONS</span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left border-b border-[var(--border)] bg-black/30">
              {["Pair", "Status", "Qty", "Buy", "Now", "Value", "P&L $", "P&L %", "24H", "Actions"].map((h) => (
                <th key={h} className="px-4 py-3 overline whitespace-nowrap">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(!rows || rows.length === 0) && (
              <tr>
                <td colSpan={10} className="px-4 py-10 text-center text-[var(--text-muted)]">
                  No positions yet — add your first via the form above.
                </td>
              </tr>
            )}
            {rows && rows.map((r) => {
              const pl = r.pl_abs;
              const plColor = pl > 0 ? "text-[var(--buy)]" : pl < 0 ? "text-[var(--sell)]" : "text-white";
              const ch = r.change_24h || 0;
              const chColor = ch > 0 ? "text-[var(--buy)]" : ch < 0 ? "text-[var(--sell)]" : "text-[var(--text-muted)]";
              return (
                <tr
                  key={r.id}
                  data-testid={TID.assetRow(r.id)}
                  className="border-b border-[var(--border)] hover:bg-[var(--surface-hover)] transition-colors"
                >
                  <td className="px-4 py-3 font-mono font-bold whitespace-nowrap">
                    <div className="flex items-center gap-2">
                      <span className={`w-1.5 h-1.5 ${r.status === "ACTIVE" ? "bg-[var(--buy)]" : "bg-[var(--text-muted)]"}`} />
                      {r.pair}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`text-[10px] tracking-[0.15em] px-2 py-1 border ${
                      r.status === "ACTIVE" ? "border-[var(--buy)] text-[var(--buy)]" : "border-[var(--text-muted)] text-[var(--text-muted)]"
                    }`}>{r.status}</span>
                  </td>
                  <td className="px-4 py-3 font-mono tabular text-right">{fmtNum(r.amount, 6)}</td>
                  <td className="px-4 py-3 font-mono tabular text-right">{fmtUsd(r.buy_price)}</td>
                  <td className="px-4 py-3 font-mono tabular text-right">{fmtUsd(r.current_price)}</td>
                  <td className="px-4 py-3 font-mono tabular text-right">{fmtUsd(r.current_value)}</td>
                  <td className={`px-4 py-3 font-mono tabular text-right font-bold ${plColor}`}>{fmtUsd(pl)}</td>
                  <td className={`px-4 py-3 font-mono tabular text-right font-bold ${plColor}`}>{fmtPct(r.pl_pct)}</td>
                  <td className={`px-4 py-3 font-mono tabular text-right ${chColor}`}>{fmtPct(ch)}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1">
                      <button
                        data-testid={TID.aiAnalyzeBtn(r.pair)}
                        onClick={() => onAnalyze(r.pair)}
                        className="p-1.5 border border-[var(--border)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
                        title="AI analyze"
                      ><Sparkle size={14} weight="bold" /></button>
                      <button
                        data-testid={TID.editAssetBtn(r.id)}
                        onClick={() => onEdit(r)}
                        className="p-1.5 border border-[var(--border)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
                        title="Edit"
                      ><PencilSimple size={14} weight="bold" /></button>
                      <button
                        data-testid={TID.deleteAssetBtn(r.id)}
                        onClick={() => onDelete(r.id)}
                        className="p-1.5 border border-[var(--border)] hover:border-[var(--sell)] hover:text-[var(--sell)]"
                        title="Delete"
                      ><Trash size={14} weight="bold" /></button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
