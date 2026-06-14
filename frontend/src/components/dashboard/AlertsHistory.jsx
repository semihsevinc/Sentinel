import React from "react";
import { fmtUsd, fmtPct } from "@/lib/apiClient";
import { TID } from "@/constants/testIds/dashboard";
import { Bell, Envelope, EnvelopeOpen, Trash, Lightning } from "@phosphor-icons/react";

const fmtTime = (iso) => {
  try { return new Date(iso).toLocaleString(); } catch { return iso; }
};

export default function AlertsHistory({ alerts, onClear }) {
  return (
    <div className="terminal-card" data-testid={TID.alertsHistory}>
      <div className="px-5 py-3 border-b border-[var(--border)] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Bell size={14} weight="bold" className="text-[var(--accent)]" />
          <div className="overline">Signal Feed</div>
          {alerts?.length > 0 && (
            <span className="text-[10px] px-1.5 py-0.5 border border-[var(--accent)] text-[var(--accent)]">{alerts.length}</span>
          )}
        </div>
        {alerts?.length > 0 && (
          <button
            data-testid={TID.clearAlertsBtn}
            onClick={onClear}
            className="text-xs text-[var(--text-muted)] hover:text-[var(--sell)] flex items-center gap-1"
          >
            <Trash size={12} weight="bold" /> CLEAR
          </button>
        )}
      </div>

      <div className="max-h-[600px] overflow-y-auto" data-testid={TID.signalsPanel}>
        {(!alerts || alerts.length === 0) && (
          <div className="p-8 text-center text-[var(--text-muted)] text-sm">
            <Lightning size={28} className="mx-auto mb-3 opacity-40" />
            No signals yet. Hit RUN CHECK or wait for the 5-min auto-scan.
          </div>
        )}
        {alerts && alerts.map((a) => {
          const isBuy = a.action === "BUY";
          const color = isBuy ? "var(--buy)" : "var(--sell)";
          return (
            <div
              key={a.id}
              data-testid={TID.signalCard(a.id)}
              className="px-5 py-4 border-b border-[var(--border)] hover:bg-[var(--surface-hover)] transition-colors"
            >
              <div className="flex items-start justify-between mb-2">
                <div className="flex items-center gap-2">
                  <span
                    className="font-display font-black text-xs tracking-[0.2em] px-2 py-1 border"
                    style={{ borderColor: color, color }}
                  >{a.action}</span>
                  <span className="font-mono font-bold">{a.pair}</span>
                  <span className="text-xs text-[var(--text-muted)]">· {a.mode === "DAY_TRADER" ? "DAY" : "LONG"}</span>
                </div>
                <span title={a.email_sent ? "Email sent" : "Email skipped"}>
                  {a.email_sent
                    ? <EnvelopeOpen size={14} className="text-[var(--buy)]" weight="bold" />
                    : <Envelope size={14} className="text-[var(--text-muted)]" weight="bold" />}
                </span>
              </div>

              <div className="grid grid-cols-3 gap-2 text-xs mb-3 font-mono tabular">
                <div>
                  <div className="overline text-[9px]">Price</div>
                  <div className="text-white">{fmtUsd(a.current_price)}</div>
                </div>
                <div>
                  <div className="overline text-[9px]">Entry</div>
                  <div className="text-white">{fmtUsd(a.target_price)}</div>
                </div>
                <div>
                  <div className="overline text-[9px]">Change</div>
                  <div style={{ color }}>{fmtPct(a.change_pct)}</div>
                </div>
              </div>

              <div className="text-xs text-[var(--text-secondary)] leading-relaxed whitespace-pre-wrap">
                {a.rationale}
              </div>

              <div className="mt-2 text-[10px] text-[var(--text-muted)] tracking-wider">
                {fmtTime(a.created_at)} · THRESHOLD {a.threshold.toFixed(1)}%
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
