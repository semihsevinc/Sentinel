import React, { useEffect, useState, useCallback } from "react";
import { api } from "@/lib/apiClient";
import { toast } from "sonner";

import TopBar from "@/components/dashboard/TopBar";
import SummaryCards from "@/components/dashboard/SummaryCards";
import LivePrices from "@/components/dashboard/LivePrices";
import AssetForm from "@/components/dashboard/AssetForm";
import PortfolioTable from "@/components/dashboard/PortfolioTable";
import AlertsHistory from "@/components/dashboard/AlertsHistory";
import SettingsDialog from "@/components/dashboard/SettingsDialog";
import AIInsight from "@/components/dashboard/AIInsight";

export default function Dashboard() {
  const [settings, setSettings] = useState(null);
  const [portfolio, setPortfolio] = useState({ rows: [], summary: null });
  const [prices, setPrices] = useState({});
  const [alerts, setAlerts] = useState([]);
  const [editing, setEditing] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [ai, setAi] = useState(null);
  const [aiLoading, setAiLoading] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const [p, pr, al] = await Promise.all([
        api.getPortfolio(),
        api.getPrices(),
        api.getAlerts(),
      ]);
      setPortfolio(p);
      setPrices(pr.prices || {});
      setAlerts(al);
    } catch (e) {
      console.error(e);
    }
  }, []);

  const refreshSettings = useCallback(async () => {
    try { setSettings(await api.getSettings()); } catch (e) { /* ignore */ }
  }, []);

  useEffect(() => {
    refresh();
    refreshSettings();
    const id = setInterval(refresh, 30000); // refresh every 30s
    return () => clearInterval(id);
  }, [refresh, refreshSettings]);

  const onModeChange = async (mode) => {
    try {
      const updated = await api.updateSettings({ mode });
      setSettings(updated);
      toast.success(`Mode: ${mode === "DAY_TRADER" ? "Day Trader" : "Long-Term"}`);
    } catch { toast.error("Failed to switch mode"); }
  };

  const handleAdd = async (payload) => {
    if (editing) {
      await api.updateAsset(editing.id, payload);
      setEditing(null);
      toast.success("Position updated");
    } else {
      await api.createAsset(payload);
      toast.success("Position added");
    }
    await refresh();
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Delete this position?")) return;
    await api.deleteAsset(id);
    toast.success("Position deleted");
    await refresh();
  };

  const handleManualCheck = async () => {
    setRefreshing(true);
    try {
      const r = await api.runSignalCheck();
      if (r.triggered > 0) toast.success(`${r.triggered} signal(s) triggered`);
      else toast.message("No signals — all positions within threshold");
      await refresh();
    } catch { toast.error("Signal check failed"); }
    finally { setRefreshing(false); }
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    await refresh();
    setRefreshing(false);
    toast.success("Refreshed");
  };

  const handleAnalyze = async (pair) => {
    setAi({ pair });
    setAiLoading(true);
    try {
      const r = await api.aiAnalyze(pair, settings?.mode || "DAY_TRADER");
      setAi({ pair, ...r });
    } catch {
      setAi({ pair, analysis: "AI analysis failed. Check API key and try again." });
    } finally { setAiLoading(false); }
  };

  const handleClearAlerts = async () => {
    if (!window.confirm("Clear all alert history?")) return;
    await api.clearAlerts();
    setAlerts([]);
    toast.success("Cleared");
  };

  return (
    <div className="min-h-screen bg-[var(--bg)] text-white">
      <TopBar
        mode={settings?.mode || "DAY_TRADER"}
        onModeChange={onModeChange}
        onOpenSettings={() => setSettingsOpen(true)}
        onRefresh={handleRefresh}
        onRunCheck={handleManualCheck}
        refreshing={refreshing}
      />

      <main className="max-w-[1600px] mx-auto px-6 py-6 space-y-6">
        <SummaryCards summary={portfolio.summary} />

        <LivePrices prices={prices} onPick={handleAnalyze} />

        {ai && <AIInsight data={ai} loading={aiLoading} onClose={() => setAi(null)} />}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <PortfolioTable
              rows={portfolio.rows}
              onEdit={setEditing}
              onDelete={handleDelete}
              onAnalyze={handleAnalyze}
            />
            <AssetForm
              onSubmit={handleAdd}
              editing={editing}
              onCancelEdit={() => setEditing(null)}
            />
          </div>
          <div className="lg:col-span-1">
            <AlertsHistory alerts={alerts} onClear={handleClearAlerts} />
          </div>
        </div>

        <footer className="text-center text-[10px] text-[var(--text-muted)] tracking-[0.2em] py-6 border-t border-[var(--border)]">
          SENTINEL//TRADER · NOT FINANCIAL ADVICE · DATA: COINGECKO · GOLD-API · GEMINI 3 FLASH
        </footer>
      </main>

      <SettingsDialog
        open={settingsOpen}
        onOpenChange={setSettingsOpen}
        settings={settings}
        onSaved={(s) => setSettings(s)}
      />
    </div>
  );
}

// Shared input class via global CSS layer (since Tailwind utilities are fine)
const styles = `
.input {
  background: #0A0A0A;
  border: 1px solid #262626;
  padding: 10px 12px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 13px;
  color: #ffffff;
  outline: none;
  width: 100%;
  border-radius: 0;
}
.input:focus { border-color: #F5D90A; box-shadow: 0 0 0 1px #F5D90A inset; }
.input::placeholder { color: #525252; }
select.input option { background: #0A0A0A; color: #ffffff; }
`;
if (typeof document !== "undefined" && !document.getElementById("dash-input-styles")) {
  const tag = document.createElement("style");
  tag.id = "dash-input-styles";
  tag.innerHTML = styles;
  document.head.appendChild(tag);
}
