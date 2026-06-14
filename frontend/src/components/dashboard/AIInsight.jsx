import React from "react";
import { TID } from "@/constants/testIds/dashboard";
import { Brain, X } from "@phosphor-icons/react";
import { fmtUsd, fmtPct } from "@/lib/apiClient";

export default function AIInsight({ data, loading, onClose }) {
  if (!loading && !data) return null;
  return (
    <div className="terminal-card relative" data-testid={TID.aiAnalyzeOutput}>
      <div className="px-5 py-3 border-b border-[var(--border)] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Brain size={14} weight="bold" className="text-[var(--accent)]" />
          <div className="overline">AI Insight {data?.pair ? `— ${data.pair}` : ""}</div>
        </div>
        <button onClick={onClose} className="text-[var(--text-muted)] hover:text-[var(--sell)]">
          <X size={14} weight="bold" />
        </button>
      </div>
      <div className="p-5">
        {loading && (
          <div className="text-sm text-[var(--text-secondary)] animate-pulse">Analyzing live data…</div>
        )}
        {!loading && data && (
          <>
            {data.price !== undefined && (
              <div className="flex gap-4 mb-3 font-mono text-sm">
                <div><span className="overline">Price</span> <span className="ml-2 text-white">{fmtUsd(data.price)}</span></div>
                <div><span className="overline">24H</span> <span className={`ml-2 ${(data.change_24h||0) >= 0 ? "text-[var(--buy)]" : "text-[var(--sell)]"}`}>{fmtPct(data.change_24h || 0)}</span></div>
              </div>
            )}
            <pre className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-[var(--text-primary)]">{data.analysis}</pre>
          </>
        )}
      </div>
    </div>
  );
}
