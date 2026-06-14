import React, { useState, useEffect } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { TID } from "@/constants/testIds/dashboard";
import { api } from "@/lib/apiClient";
import { toast } from "sonner";
import { FloppyDisk, Key, Envelope, Percent, CheckCircle, PaperPlaneTilt, Clock } from "@phosphor-icons/react";

export default function SettingsDialog({ open, onOpenChange, settings, onSaved }) {
  const [threshold, setThreshold] = useState(5);
  const [interval, setIntervalMin] = useState(30);
  const [email, setEmail] = useState("");
  const [resendKey, setResendKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    if (settings) {
      setThreshold(settings.threshold_pct ?? 5);
      setIntervalMin(settings.check_interval_minutes ?? 30);
      setEmail(settings.recipient_email ?? "");
      setResendKey("");
    }
  }, [settings, open]);

  const save = async () => {
    setSaving(true);
    try {
      const payload = {
        threshold_pct: parseFloat(threshold),
        check_interval_minutes: parseInt(interval, 10),
        recipient_email: email,
      };
      if (resendKey.trim()) payload.resend_api_key = resendKey.trim();
      const updated = await api.updateSettings(payload);
      onSaved(updated);
      toast.success(
        resendKey.trim()
          ? `Settings saved · Resend key stored (${updated.resend_api_key_masked})`
          : `Settings saved · scan every ${updated.check_interval_minutes} min`
      );
      setResendKey("");
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Failed to save settings");
    } finally { setSaving(false); }
  };

  const sendTest = async () => {
    setTesting(true);
    try {
      const r = await api.sendTestEmail();
      toast.success(`Test email sent to ${r.recipient}`);
    } catch (e) {
      const msg = e?.response?.data?.detail || "Test email failed";
      toast.error(msg);
    } finally { setTesting(false); }
  };

  const keySaved = Boolean(settings?.resend_api_key_masked);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        data-testid={TID.settingsDialog}
        className="bg-[var(--surface)] border border-[var(--border)] rounded-none max-w-lg p-0"
      >
        <DialogHeader className="px-6 py-4 border-b border-[var(--border)]">
          <DialogTitle className="font-display font-black tracking-[0.15em] text-sm">
            SYSTEM CONFIGURATION
          </DialogTitle>
        </DialogHeader>

        <div className="p-6 space-y-5">
          <div className="grid grid-cols-2 gap-3">
            <Field icon={Percent} label="Threshold (%)" hint="±24h move that triggers a signal">
              <input
                data-testid={TID.thresholdInput}
                type="number" step="0.1" min="0.1"
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
                className="input"
              />
            </Field>
            <Field icon={Clock} label="Scan Interval (min)" hint="How often the market is scanned">
              <input
                data-testid={TID.intervalInput}
                type="number" step="1" min="1" max="1440"
                value={interval}
                onChange={(e) => setIntervalMin(e.target.value)}
                className="input"
              />
            </Field>
          </div>

          <Field icon={Envelope} label="Recipient Email" hint="Single consolidated email per new signal set">
            <input
              data-testid={TID.recipientEmailInput}
              type="email" value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="input"
              placeholder="you@example.com"
            />
          </Field>

          <div className="space-y-1.5">
            <span className="overline flex items-center gap-1.5">
              <Key size={11} weight="bold" /> Resend API Key
              {keySaved && (
                <span
                  data-testid={TID.resendKeyStatus}
                  className="ml-2 inline-flex items-center gap-1 px-1.5 py-0.5 border border-[var(--buy)] text-[var(--buy)] text-[9px] tracking-[0.15em]"
                >
                  <CheckCircle size={9} weight="fill" /> SAVED · {settings.resend_api_key_masked}
                </span>
              )}
            </span>
            <input
              data-testid={TID.resendKeyInput}
              type="password" value={resendKey}
              onChange={(e) => setResendKey(e.target.value)}
              className="input"
              placeholder={keySaved ? "Paste a new key to replace, or leave empty" : "re_..."}
            />
            <span className="text-[10px] text-[var(--text-muted)]">
              {keySaved
                ? "Key stored server-side and never displayed in full."
                : "Get a free key at resend.com → API Keys. Leave empty to disable email alerts."}
            </span>
          </div>

          <div className="text-[10px] text-[var(--text-muted)] border border-[var(--border)] p-3 leading-relaxed">
            <span className="text-[var(--accent)] font-bold">SIGNAL LOGIC:</span> Signals come from
            <strong className="text-white"> live 24h market moves</strong> across all 32 supported pairs —
            NOT from your portfolio entries. A consolidated email is sent
            <strong className="text-white"> only when the signal set changes</strong>, so the same alerts won't be re-mailed every {interval || 30} minutes.
          </div>

          <div className="grid grid-cols-2 gap-3 pt-1">
            <button
              data-testid={TID.saveSettingsBtn}
              onClick={save}
              disabled={saving}
              className="py-3 bg-[var(--accent)] text-black font-display font-bold tracking-[0.2em] text-sm hover:brightness-110 transition-all flex items-center justify-center gap-2 disabled:opacity-50"
            >
              <FloppyDisk size={16} weight="bold" /> {saving ? "SAVING…" : "SAVE"}
            </button>
            <button
              data-testid={TID.testEmailBtn}
              onClick={sendTest}
              disabled={testing || !keySaved}
              title={!keySaved ? "Save a Resend key first" : "Send a test email to verify config"}
              className="py-3 border border-[var(--border)] hover:border-[var(--accent)] hover:text-[var(--accent)] font-display font-bold tracking-[0.2em] text-sm transition-colors flex items-center justify-center gap-2 disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <PaperPlaneTilt size={16} weight="bold" /> {testing ? "SENDING…" : "TEST EMAIL"}
            </button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

const Field = ({ icon: Icon, label, hint, children }) => (
  <label className="flex flex-col gap-1.5">
    <span className="overline flex items-center gap-1.5">
      {Icon && <Icon size={11} weight="bold" />}{label}
    </span>
    {children}
    {hint && <span className="text-[10px] text-[var(--text-muted)]">{hint}</span>}
  </label>
);
