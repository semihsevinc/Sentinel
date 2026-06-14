// Test IDs for AI Investment Assistant
export const TID = {
  // Top bar
  appTitle: "app-title",
  modeToggle: "mode-toggle",
  modeDayTrader: "mode-day-trader",
  modeLongTerm: "mode-long-term",
  openSettings: "open-settings-btn",
  refreshPrices: "refresh-prices-btn",
  runSignalCheck: "run-signal-check-btn",

  // Summary
  totalValue: "total-value",
  totalCost: "total-cost",
  unrealizedPl: "unrealized-pl",
  realizedPl: "realized-pl",
  activeCount: "active-count",

  // Asset form
  assetForm: "asset-form",
  assetPair: "asset-pair-select",
  assetAmount: "asset-amount-input",
  assetBuyPrice: "asset-buy-price-input",
  assetStatus: "asset-status-toggle",
  assetSellPrice: "asset-sell-price-input",
  assetNote: "asset-note-input",
  addAssetBtn: "add-asset-btn",
  cancelEditBtn: "cancel-edit-btn",

  // Portfolio table
  portfolioTable: "portfolio-table",
  assetRow: (id) => `asset-row-${id}`,
  editAssetBtn: (id) => `edit-asset-btn-${id}`,
  deleteAssetBtn: (id) => `delete-asset-btn-${id}`,

  // Live prices
  livePricesGrid: "live-prices-grid",
  priceCell: (pair) => `price-${pair.replace("/", "-")}`,

  // Signals
  signalsPanel: "signals-panel",
  signalCard: (id) => `signal-${id}`,
  alertsHistory: "alerts-history",
  clearAlertsBtn: "clear-alerts-btn",

  // Settings dialog
  settingsDialog: "settings-dialog",
  thresholdInput: "threshold-input",
  intervalInput: "interval-input",
  recipientEmailInput: "recipient-email-input",
  resendKeyInput: "resend-key-input",
  resendKeyStatus: "resend-key-status",
  saveSettingsBtn: "save-settings-btn",
  testEmailBtn: "send-test-email-btn",

  // AI analyze
  aiAnalyzeBtn: (pair) => `ai-analyze-${pair.replace("/", "-")}`,
  aiAnalyzeOutput: "ai-analyze-output",
};
