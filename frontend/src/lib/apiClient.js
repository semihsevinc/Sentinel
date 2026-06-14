import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

const http = axios.create({ baseURL: API, timeout: 30000 });

export const api = {
  getPairs: () => http.get("/supported-pairs").then(r => r.data),
  getPrices: (pairs) => http.get("/prices", { params: pairs ? { pairs: pairs.join(",") } : {} }).then(r => r.data),
  getAssets: () => http.get("/assets").then(r => r.data),
  createAsset: (a) => http.post("/assets", a).then(r => r.data),
  updateAsset: (id, a) => http.put(`/assets/${id}`, a).then(r => r.data),
  deleteAsset: (id) => http.delete(`/assets/${id}`).then(r => r.data),
  getPortfolio: () => http.get("/portfolio").then(r => r.data),
  getSettings: () => http.get("/settings").then(r => r.data),
  updateSettings: (s) => http.put("/settings", s).then(r => r.data),
  getAlerts: () => http.get("/alerts").then(r => r.data),
  clearAlerts: () => http.delete("/alerts").then(r => r.data),
  runSignalCheck: () => http.post("/signals/check").then(r => r.data),
  forceSignalCheck: () => http.post("/signals/check?force=true").then(r => r.data),
  aiAnalyze: (pair, mode) => http.post("/ai/analyze", { pair, mode }).then(r => r.data),
  sendTestEmail: () => http.post("/email/test").then(r => r.data),
  triggerSignalCheck: (force = false) => http.post(`/signals/check${force ? "?force=true" : ""}`).then(r => r.data),
};

export const fmtUsd = (n, digits = 2) => {
  if (n === null || n === undefined || isNaN(n)) return "—";
  const abs = Math.abs(n);
  const d = abs > 1000 ? 2 : abs > 1 ? 2 : 4;
  return new Intl.NumberFormat("en-US", {
    style: "currency", currency: "USD",
    minimumFractionDigits: digits ?? d, maximumFractionDigits: digits ?? d,
  }).format(n);
};

export const fmtPct = (n) => {
  if (n === null || n === undefined || isNaN(n)) return "—";
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(2)}%`;
};

export const fmtNum = (n, d = 4) => {
  if (n === null || n === undefined || isNaN(n)) return "—";
  return Number(n).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: d });
};
