import React from "react";
import { Lightning, ChartLineUp, Gear, ArrowsClockwise, Pulse } from "@phosphor-icons/react";
import { TID } from "@/constants/testIds/dashboard";

export default function TopBar({ mode, onModeChange, onOpenSettings, onRefresh, onRunCheck, refreshing }) {
  return (
    <header className="terminal-card border-b" data-testid="top-bar">
      <div className="max-w-[1600px] mx-auto px-6 py-4 flex items-center justify-between flex-wrap gap-4">
        <div className="flex items-center gap-4">
          <div className="w-10 h-10 border border-[var(--accent)] flex items-center justify-center">
            <Lightning size={22} weight="fill" className="text-[var(--accent)]" />
          </div>
          <div>
            <h1 className="font-display text-xl font-black tracking-tight leading-none" data-testid={TID.appTitle}>
              SENTINEL <span className="text-[var(--accent)]">//</span> TRADER
            </h1>
            <p className="overline mt-1">AI Investment Assistant · Crypto + Gold</p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center gap-2 px-3 py-2 border border-[var(--border)] bg-[var(--surface)]">
            <span className="w-2 h-2 bg-[var(--buy)] live-dot" />
            <span className="text-xs text-[var(--text-secondary)]">LIVE</span>
          </div>

          <div className="flex border border-[var(--border)]" data-testid={TID.modeToggle}>
            <button
              data-testid={TID.modeDayTrader}
              onClick={() => onModeChange("DAY_TRADER")}
              className={`px-4 py-2 text-xs font-display font-bold tracking-[0.15em] transition-colors ${
                mode === "DAY_TRADER" ? "bg-[var(--accent)] text-black" : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
              }`}
            >
              <Pulse size={14} className="inline mr-2" weight="bold" />DAY TRADER
            </button>
            <button
              data-testid={TID.modeLongTerm}
              onClick={() => onModeChange("LONG_TERM")}
              className={`px-4 py-2 text-xs font-display font-bold tracking-[0.15em] transition-colors border-l border-[var(--border)] ${
                mode === "LONG_TERM" ? "bg-[var(--accent)] text-black" : "text-[var(--text-secondary)] hover:bg-[var(--surface-hover)]"
              }`}
            >
              <ChartLineUp size={14} className="inline mr-2" weight="bold" />LONG-TERM
            </button>
          </div>

          <button
            data-testid={TID.refreshPrices}
            onClick={onRefresh}
            className="px-3 py-2 border border-[var(--border)] hover:border-[var(--accent)] hover:text-[var(--accent)] transition-colors"
            title="Refresh prices"
          >
            <ArrowsClockwise size={16} weight="bold" className={refreshing ? "animate-spin" : ""} />
          </button>

          <button
            data-testid={TID.runSignalCheck}
            onClick={onRunCheck}
            className="px-4 py-2 border border-[var(--border)] hover:border-[var(--accent)] hover:text-[var(--accent)] text-xs font-display font-bold tracking-[0.15em] transition-colors"
          >
            RUN CHECK
          </button>

          <button
            data-testid={TID.openSettings}
            onClick={onOpenSettings}
            className="px-3 py-2 border border-[var(--border)] hover:border-[var(--accent)] hover:text-[var(--accent)] transition-colors"
            title="Settings"
          >
            <Gear size={16} weight="bold" />
          </button>
        </div>
      </div>
    </header>
  );
}
