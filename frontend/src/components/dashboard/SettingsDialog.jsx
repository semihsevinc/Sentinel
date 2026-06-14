import React, { useState, useEffect } from "react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { TID } from "@/constants/testIds/dashboard";
import { api } from "@/lib/apiClient";
import { toast } from "sonner";
import { FloppyDisk, Key, Envelope, Percent } from "@phosphor-icons/react";

export default function SettingsDialog({ open, onOpenChange, settings, onSaved }) {
  const [threshold, setThreshold] = useState(5);
  const [email, setEmail] = useState("");
  const [resendKey, setResendKey] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (settings) {
      setThreshold(settings.threshold_pct ?? 5);
      setEmail(settings.recipient_email ?? "");
      setResendKey("");
    }
  }, [settings, open]);

  const save = async () => {
    setSaving(true);
    try {
      const payload = {
        threshold_pct: parseFloat(threshold),
        recipient_email: email,
      };
      if (resendKey.trim()) payload.resend_api_key = resendKey.trim();
      const updated = await api.updateSettings(payload);
      onSaved(updated);
      toast.success("Settings saved");
      onOpenChange(false);
    } catch (e) {
      toast.error("Failed to save settings");
    } finally { setSaving(false); }
  };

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
          <Field icon={Percent} label="Alert Threshold (%)" hint="Trigger signals when |change| exceeds this">
            <input
              data-testid={TID.thresholdInput}
              type="number" step="0.1" min="0.1"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              className="input"
            />
          </Field>

          <Field icon={Envelope} label="Recipient Email" hint="Where BUY/SELL emails are sent">
            <input
              data-testid={TID.recipientEmailInput}
              type="email" value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="input"
              placeholder="you@example.com"
            />
          </Field>

          <Field
            icon={Key}
            label="Resend API Key"
            hint={settings?.resend_api_key_masked ? `Saved: ${settings.resend_api_key_masked} — paste a new one to replace` : "Get a free key at resend.com — leave empty to disable email"}
          >
            <input
              data-testid={TID.resendKeyInput}
              type="password" value={resendKey}
              onChange={(e) => setResendKey(e.target.value)}
              className="input"
              placeholder="re_..."
            />
          </Field>

          <button
            data-testid={TID.saveSettingsBtn}
            onClick={save}
            disabled={saving}
            className="w-full py-3 bg-[var(--accent)] text-black font-display font-bold tracking-[0.2em] text-sm hover:brightness-110 transition-all flex items-center justify-center gap-2 disabled:opacity-50"
          >
            <FloppyDisk size={16} weight="bold" /> {saving ? "SAVING…" : "SAVE CONFIG"}
          </button>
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
