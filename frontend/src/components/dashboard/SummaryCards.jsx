import React from "react";
import { fmtUsd, fmtPct } from "@/lib/apiClient";
import { TID } from "@/constants/testIds/dashboard";
import { TrendUp, TrendDown, Wallet, Coins, CheckCircle } from "@phosphor-icons/react";

const Stat = ({ label, value, sub, color, icon: Icon, testid }) => (
  <div className="terminal-card p-5 relative">
    <div className="flex items-start justify-between mb-3">
      <span className="overline">{label}</span>
      {Icon && <Icon size={16} className="text-[var(--text-muted)]" weight="bold" />}
    </div>
    <div className={`font-mono text-2xl md:text-3xl font-bold tabular ${color || "text-white"}`} data-testid={testid}>
      {value}
    </div>
    {sub && <div className="mt-2 text-xs text-[var(--text-secondary)] tabular">{sub}</div>}
  </div>
);

export default function SummaryCards({ summary }) {
  if (!summary) return null;
  const unrealColor = summary.unrealized_pl > 0 ? "text-[var(--buy)]" : summary.unrealized_pl < 0 ? "text-[var(--sell)]" : "text-white";
  const realColor = summary.realized_pl > 0 ? "text-[var(--buy)]" : summary.realized_pl < 0 ? "text-[var(--sell)]" : "text-white";
  const pctColor = summary.total_pl_pct > 0 ? "text-[var(--buy)]" : summary.total_pl_pct < 0 ? "text-[var(--sell)]" : "text-white";

  return (
    <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
      <Stat
        label="Portfolio Value"
        value={fmtUsd(summary.total_value)}
        sub={`COST ${fmtUsd(summary.total_cost)}`}
        icon={Wallet}
        testid={TID.totalValue}
      />
      <Stat
        label="Unrealized P&L"
        value={fmtUsd(summary.unrealized_pl)}
        sub={fmtPct(summary.total_pl_pct)}
        color={unrealColor}
        icon={summary.unrealized_pl >= 0 ? TrendUp : TrendDown}
        testid={TID.unrealizedPl}
      />
      <Stat
        label="Realized P&L"
        value={fmtUsd(summary.realized_pl)}
        sub={`${summary.closed_count} closed pos.`}
        color={realColor}
        icon={CheckCircle}
        testid={TID.realizedPl}
      />
      <Stat
        label="Total Return"
        value={fmtPct(summary.total_pl_pct)}
        sub="vs cost basis"
        color={pctColor}
        icon={summary.total_pl_pct >= 0 ? TrendUp : TrendDown}
      />
      <Stat
        label="Active Positions"
        value={summary.active_count}
        sub={`${summary.closed_count} closed`}
        icon={Coins}
        testid={TID.activeCount}
      />
    </div>
  );
}
