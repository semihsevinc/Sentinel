# SENTINEL // TRADER — AI Investment Assistant

## Original Problem Statement
Autonomous AI Investment Assistant for Cryptocurrency + Gold markets with interactive Tailwind dashboard, P&L tracking, threshold-based BUY/SELL signals and automated email alerts. Day Trader vs Long-Term Investor modes.

## Architecture
- Frontend: React + Tailwind + shadcn/ui (Chivo + JetBrains Mono, terminal aesthetic)
- Backend: FastAPI + Motor (MongoDB) + APScheduler (5-min polling)
- Data: CoinGecko (free) + gold-api.com (free) with 60s in-memory cache
- AI: Gemini 3 Flash via Emergent LLM key (emergentintegrations)
- Email: Resend (key configurable in Settings UI)

## What's Been Implemented (2026-02)
- Live prices for 13 pairs (BTC, ETH, SOL, BNB, XRP, ADA, DOGE, AVAX, DOT, LINK, POL, LTC + GOLD/USD)
- Portfolio CRUD with ACTIVE/CLOSED status, live unrealized + realized P&L
- Mode toggle (Day Trader / Long-Term Investor) persisted in settings
- Threshold-based BUY/SELL signal generation with Gemini AI rationale
- Resend HTML email alerts with mode, prices, catalyst, risk/reward, disclaimer
- 5-min APScheduler auto-check with 30-min de-dup per pair+action
- Signal feed UI + on-demand AI analysis per pair
- Settings dialog for threshold, recipient email, Resend API key

## Backend Routes (all /api prefixed)
- GET / · supported-pairs · prices · assets · portfolio · settings · alerts
- POST assets · signals/check · ai/analyze
- PUT assets/{id} · settings
- DELETE assets/{id} · alerts

## Testing
- Backend pytest 15/15 passing (`/app/backend/tests/backend_test.py`)
- Frontend critical flows verified end-to-end via testing_agent_v3

## Deployment
- Static deployment health check: PASS (no blockers)

## Prioritized Backlog
- P1: Charts (15m/1h/4h/Daily/Weekly TradingView embed per asset)
- P1: News sentiment feed (CryptoPanic / RSS aggregation)
- P2: Configurable de-dup window in settings
- P2: Multi-recipient email lists
- P2: Module split (services/, routes/) as server.py grows
- P3: Export portfolio CSV, multi-currency display
