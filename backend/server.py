from fastapi import FastAPI, APIRouter, HTTPException
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import os
import logging
import asyncio
import uuid
import httpx
import resend
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime, timezone

from emergentintegrations.llm.chat import LlmChat, UserMessage

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# ---------- DB ----------
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# ---------- Config ----------
EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY', '')
RESEND_API_KEY = os.environ.get('RESEND_API_KEY', '')
SENDER_EMAIL = os.environ.get('SENDER_EMAIL', 'onboarding@resend.dev')
DEFAULT_RECIPIENT = os.environ.get('RECIPIENT_EMAIL', '')

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# CoinGecko mapping
CG_IDS = {
    "BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana", "BNB": "binancecoin",
    "XRP": "ripple", "ADA": "cardano", "DOGE": "dogecoin", "POL": "polygon-ecosystem-token",
    "AVAX": "avalanche-2", "DOT": "polkadot", "LINK": "chainlink", "LTC": "litecoin",
    "USDT": "tether",
    # Extended portfolio
    "ARB": "arbitrum", "ATH": "aethir", "ATOM": "cosmos", "BEAM": "beam-2",
    "ENA": "ethena", "EOS": "eos", "ERA": "caldera", "FIDA": "bonfida",
    "MORPHO": "morpho", "PAXG": "pax-gold", "PUMP": "pump-fun", "PYTH": "pyth-network",
    "RAY": "raydium", "SKY": "sky", "TRUMP": "official-trump", "WCT": "connect-token-wct",
    "WIF": "dogwifcoin", "WLD": "worldcoin-wld", "XAUT": "tether-gold",
}

SUPPORTED_PAIRS = [
    "BTC/USDT", "ETH/USDT", "SOL/USDT", "BNB/USDT", "XRP/USDT",
    "ADA/USDT", "DOGE/USDT", "AVAX/USDT", "DOT/USDT", "LINK/USDT",
    "POL/USDT", "LTC/USDT",
    "ARB/USDT", "ATH/USDT", "ATOM/USDT", "BEAM/USDT", "ENA/USDT",
    "EOS/USDT", "ERA/USDT", "FIDA/USDT", "MORPHO/USDT", "PAXG/USDT",
    "PUMP/USDT", "PYTH/USDT", "RAY/USDT", "SKY/USDT", "TRUMP/USDT",
    "WCT/USDT", "WIF/USDT", "WLD/USDT", "XAUT/USDT",
    "GOLD/USD",
]

# Price cache + rate-limit protection (CoinGecko free tier is ~10-30 req/min per IP)
_price_cache: Dict[str, Dict] = {"data": {}, "ts": 0.0}
_CACHE_TTL = 120                # serve from cache for 2 min
_COOLDOWN_AFTER_429 = 90        # after a 429, do not retry for this many seconds
_last_failed_ts: float = 0.0
_last_429_log_ts: float = 0.0   # rate-limit log noise
_price_lock = asyncio.Lock()    # prevent stampede on cache miss

# ---------- Models ----------
class Asset(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    pair: str
    amount: float
    buy_price: float
    status: str = "ACTIVE"  # ACTIVE / CLOSED
    sell_price: Optional[float] = None
    note: Optional[str] = ""
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class AssetIn(BaseModel):
    pair: str
    amount: float
    buy_price: float
    status: str = "ACTIVE"
    sell_price: Optional[float] = None
    note: Optional[str] = ""

class Settings(BaseModel):
    id: str = "default"
    mode: str = "DAY_TRADER"  # DAY_TRADER / LONG_TERM
    threshold_pct: float = 5.0
    recipient_email: str = ""
    resend_api_key: str = ""
    check_interval_minutes: int = 30          # how often the scheduler runs
    last_email_signature: str = ""            # hash of last sent signal set (de-dup)
    last_email_sent_at: str = ""              # ISO timestamp of last email

class Alert(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    pair: str
    action: str  # BUY / SELL
    current_price: float
    target_price: float
    change_pct: float
    rationale: str
    mode: str
    threshold: float
    email_sent: bool = False
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# ---------- Price fetchers ----------
async def fetch_okx_prices(symbols: List[str]) -> Dict[str, Dict[str, float]]:
    """Primary crypto source — OKX public spot tickers. No auth, no per-IP rate limits."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as c:
            r = await c.get("https://www.okx.com/api/v5/market/tickers?instType=SPOT")
            r.raise_for_status()
            data = r.json().get("data", [])
        # Build lookup: {"BTC-USDT": ticker_dict}
        lookup = {t["instId"]: t for t in data}
        out: Dict[str, Dict[str, float]] = {}
        for sym in symbols:
            t = lookup.get(f"{sym}-USDT")
            if not t:
                continue
            try:
                last = float(t["last"])
                open24 = float(t["open24h"])
                change = ((last - open24) / open24 * 100) if open24 > 0 else 0.0
                out[sym] = {"price": last, "change_24h": change}
            except (KeyError, ValueError, TypeError):
                continue
        return out
    except Exception as e:
        logger.warning(f"OKX fetch failed: {e}")
        return {}

async def fetch_crypto_prices(symbols: List[str]) -> Dict[str, Dict[str, float]]:
    """CoinGecko fallback. Used only for symbols not on OKX or when OKX is down."""
    global _last_failed_ts, _last_429_log_ts
    import time as _t
    ids = [CG_IDS[s] for s in symbols if s in CG_IDS]
    if not ids:
        return {}
    url = f"https://api.coingecko.com/api/v3/simple/price?ids={','.join(ids)}&vs_currencies=usd&include_24hr_change=true"
    try:
        async with httpx.AsyncClient(timeout=10.0) as c:
            r = await c.get(url)
        if r.status_code == 429:
            _last_failed_ts = _t.time()
            if _t.time() - _last_429_log_ts > 60:
                logger.warning(f"CoinGecko rate-limited (HTTP 429). Backing off {_COOLDOWN_AFTER_429}s.")
                _last_429_log_ts = _t.time()
            return {}
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or ("status" in data and isinstance(data.get("status"), dict) and data["status"].get("error_code")):
            _last_failed_ts = _t.time()
            return {}
        out = {}
        for sym in symbols:
            cid = CG_IDS.get(sym)
            entry = data.get(cid) if cid else None
            if isinstance(entry, dict) and "usd" in entry:
                out[sym] = {
                    "price": float(entry["usd"]),
                    "change_24h": float(entry.get("usd_24h_change", 0.0) or 0.0)
                }
        return out
    except Exception as e:
        _last_failed_ts = _t.time()
        logger.warning(f"CoinGecko fetch failed: {e}")
        return {}

async def fetch_gold_price() -> Optional[Dict[str, float]]:
    try:
        async with httpx.AsyncClient(timeout=10.0) as c:
            r = await c.get("https://api.gold-api.com/price/XAU")
            r.raise_for_status()
            d = r.json()
            return {"price": float(d.get("price", 0)), "change_24h": 0.0}
    except Exception as e:
        logger.warning(f"Gold API failed: {e}")
        return None

async def get_all_prices(pairs: List[str]) -> Dict[str, Dict[str, float]]:
    import time as _t
    cached = _price_cache["data"]
    age = _t.time() - _price_cache["ts"]

    # Serve cache if fresh
    if age < _CACHE_TTL and all(p in cached for p in pairs):
        return {p: cached[p] for p in pairs if p in cached}

    # Cooldown: if we recently hit 429/error, do NOT retry — just serve stale cache
    if (_t.time() - _last_failed_ts) < _COOLDOWN_AFTER_429 and cached:
        return {p: cached[p] for p in pairs if p in cached}

    # Single-flight: only one refresh in-flight at a time
    async with _price_lock:
        # Re-check after acquiring lock (another coroutine may have just refreshed)
        cached = _price_cache["data"]
        age = _t.time() - _price_cache["ts"]
        if age < _CACHE_TTL and all(p in cached for p in pairs):
            return {p: cached[p] for p in pairs if p in cached}
        if (_t.time() - _last_failed_ts) < _COOLDOWN_AFTER_429 and cached:
            return {p: cached[p] for p in pairs if p in cached}

        crypto_syms = [p.split("/")[0] for p in SUPPORTED_PAIRS if p != "GOLD/USD"]

        # PRIMARY: OKX (no rate limits, geo-unrestricted from our region) + Gold API
        okx_task = fetch_okx_prices(crypto_syms)
        gold_task = fetch_gold_price()
        okx_crypto, gold = await asyncio.gather(okx_task, gold_task, return_exceptions=True)
        okx_crypto = okx_crypto if isinstance(okx_crypto, dict) else {}
        gold = gold if isinstance(gold, dict) else None

        # FALLBACK: CoinGecko for symbols missing from OKX
        missing_syms = [s for s in crypto_syms if s not in okx_crypto]
        cg_crypto = {}
        if missing_syms:
            cg_crypto = await fetch_crypto_prices(missing_syms)

        # Merge crypto sources (OKX takes precedence)
        crypto = {**cg_crypto, **okx_crypto}

        fresh: Dict[str, Dict[str, float]] = {}
        for p in SUPPORTED_PAIRS:
            if p == "GOLD/USD":
                if gold:
                    fresh[p] = gold
            else:
                base = p.split("/")[0]
                if base in crypto:
                    fresh[p] = crypto[base]

        # Merge: prefer fresh data, keep cached values for missing pairs
        merged = {**cached, **fresh}
        if merged:
            _price_cache["data"] = merged
            if fresh:  # only bump ts if we actually got new data
                _price_cache["ts"] = _t.time()
        return {p: merged[p] for p in pairs if p in merged}


# ---------- Settings helper ----------
async def get_settings_doc() -> Settings:
    doc = await db.settings.find_one({"id": "default"}, {"_id": 0})
    if not doc:
        s = Settings(recipient_email=DEFAULT_RECIPIENT, resend_api_key=RESEND_API_KEY)
        await db.settings.insert_one(s.model_dump())
        return s
    return Settings(**doc)


# ---------- AI Rationale (market-based, batched) ----------
async def ai_market_rationale_batch(signals: List[dict], mode: str) -> Dict[str, str]:
    """signals: [{pair, price, change_24h, action}, ...]. Returns {pair: rationale_text}."""
    if not signals:
        return {}
    if not EMERGENT_LLM_KEY:
        return {
            s["pair"]: f"- 24h price action: {s['change_24h']:+.2f}%\n- Threshold breach triggered {s['action']} signal\n- Mode: {mode}"
            for s in signals
        }
    try:
        sys_msg = (
            "You are a concise crypto/gold market analyst. For EACH asset given, produce exactly 3 short bullets "
            "(prefix '- ', no markdown bold) covering: (1) market trend reading, (2) sentiment / catalyst context, "
            "(3) risk note. Each bullet ≤18 words. Keep it market-data driven; do NOT reference the user's portfolio. "
            "Output format STRICTLY as JSON: {\"PAIR/USDT\": \"- bullet1\\n- bullet2\\n- bullet3\", ...}. "
            "No prose outside the JSON."
        )
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"market-{uuid.uuid4().hex[:8]}",
            system_message=sys_msg,
        ).with_model("gemini", "gemini-3-flash-preview")
        rows = "\n".join(
            f"- {s['pair']} | price ${s['price']:,.4f} | 24h {s['change_24h']:+.2f}% | signal {s['action']}"
            for s in signals
        )
        mode_ctx = "short-term 15m/1h/4h momentum" if mode == "DAY_TRADER" else "daily/weekly macro positioning"
        prompt = f"Mode: {mode} ({mode_ctx})\nAssets with triggered signals:\n{rows}\n\nReturn JSON map of pair to rationale."
        chunks = []
        async for ev in chat.stream_message(UserMessage(text=prompt)):
            cls_name = type(ev).__name__
            if cls_name == "TextDelta":
                chunks.append(ev.content)
            elif cls_name == "StreamDone":
                break
        text = "".join(chunks).strip()
        # Extract JSON from the response (Gemini sometimes wraps in ```json blocks)
        import re, json as _json
        m = re.search(r"\{[\s\S]*\}", text)
        if m:
            try:
                parsed = _json.loads(m.group(0))
                if isinstance(parsed, dict):
                    return {k: str(v) for k, v in parsed.items()}
            except Exception:
                pass
        # Fallback: same rationale for all
        return {s["pair"]: text or f"- {s['action']} signal at {s['change_24h']:+.2f}% 24h move." for s in signals}
    except Exception as e:
        logger.warning(f"AI batch rationale failed: {e}")
        return {s["pair"]: f"- {s['action']} signal: {s['change_24h']:+.2f}% 24h move (AI offline)." for s in signals}


# ---------- Email ----------
def _signal_row(s: dict) -> str:
    color = "#00E676" if s["action"] == "BUY" else "#FF3B30"
    rationale_html = "".join(
        f"<div style='margin:2px 0;color:#D4D4D4;'>{line.lstrip('- ').strip()}</div>"
        for line in (s.get("rationale") or "").splitlines() if line.strip()
    )
    return f"""
    <tr><td style="padding:14px 16px;border-bottom:1px solid #262626;vertical-align:top;">
      <table width="100%" cellpadding="0" cellspacing="0">
        <tr>
          <td style="width:90px;">
            <span style="display:inline-block;padding:4px 10px;border:1px solid {color};color:{color};font-weight:700;letter-spacing:2px;font-size:11px;">{s['action']}</span>
          </td>
          <td style="color:#fff;font-weight:700;font-size:14px;">{s['pair']}</td>
          <td style="text-align:right;color:#fff;font-family:monospace;">${s['price']:,.4f}</td>
          <td style="text-align:right;width:90px;color:{color};font-family:monospace;font-weight:700;">{s['change_24h']:+.2f}%</td>
        </tr>
      </table>
      <div style="margin-top:8px;font-size:12px;line-height:1.6;">{rationale_html}</div>
    </td></tr>
    """

def build_consolidated_email(signals: List[dict], mode: str, threshold: float) -> str:
    rows = "".join(_signal_row(s) for s in signals)
    buy_count = sum(1 for s in signals if s["action"] == "BUY")
    sell_count = sum(1 for s in signals if s["action"] == "SELL")
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""
    <table width="100%" cellpadding="0" cellspacing="0" style="font-family:'Courier New',monospace;background:#050505;color:#fff;padding:24px;">
      <tr><td style="border:1px solid #262626;">
        <div style="padding:20px 16px 12px;border-bottom:1px solid #262626;">
          <div style="color:#F5D90A;letter-spacing:3px;font-size:11px;">SENTINEL // TRADER · MARKET SIGNALS</div>
          <h2 style="color:#fff;margin:6px 0 8px;font-size:20px;">{len(signals)} signals · {buy_count} BUY · {sell_count} SELL</h2>
          <div style="color:#A3A3A3;font-size:12px;">Mode: {mode} · Threshold: ±{threshold:.2f}% · {ts}</div>
        </div>
        <table width="100%" cellpadding="0" cellspacing="0">{rows}</table>
        <div style="padding:14px 16px;font-size:10px;color:#525252;border-top:1px solid #262626;line-height:1.6;">
          DISCLAIMER: These signals are derived from 24h market price action only and are not personalized to your portfolio. Crypto and gold markets are highly volatile. This is automated analysis, not financial advice. Always do your own research.
        </div>
      </td></tr>
    </table>
    """

async def send_consolidated_email(signals: List[dict], settings: Settings) -> bool:
    key = settings.resend_api_key or RESEND_API_KEY
    to = settings.recipient_email or DEFAULT_RECIPIENT
    if not key or not to:
        logger.warning("Resend key or recipient not configured. Skipping email.")
        return False
    try:
        resend.api_key = key
        buy_count = sum(1 for s in signals if s["action"] == "BUY")
        sell_count = sum(1 for s in signals if s["action"] == "SELL")
        subj = f"[Sentinel] {len(signals)} market signals — {buy_count} BUY · {sell_count} SELL"
        params = {
            "from": SENDER_EMAIL,
            "to": [to],
            "subject": subj,
            "html": build_consolidated_email(signals, settings.mode, settings.threshold_pct),
        }
        await asyncio.to_thread(resend.Emails.send, params)
        return True
    except Exception as e:
        logger.error(f"Consolidated email send failed: {e}")
        return False


# ---------- Signal check core (market-based) ----------
def _signal_signature(signals: List[dict]) -> str:
    """Stable hash of the (pair, action) set so we don't re-email the same alerts."""
    import hashlib
    items = sorted([f"{s['pair']}:{s['action']}" for s in signals])
    return hashlib.sha1("|".join(items).encode()).hexdigest()[:16]

async def run_signal_check() -> dict:
    """Scan ALL supported pairs for 24h price moves crossing the threshold.
    Signal direction is based on MARKET action only — independent of user's portfolio.
    Sends ONE consolidated email per distinct signal set (deduped via signature hash).
    """
    settings = await get_settings_doc()
    prices = await get_all_prices(SUPPORTED_PAIRS)
    if not prices:
        return {"triggered": 0, "email_sent": False, "reason": "no price data"}

    candidates: List[dict] = []
    for pair, info in prices.items():
        change = float(info.get("change_24h", 0.0) or 0.0)
        if abs(change) < settings.threshold_pct:
            continue
        # Market convention used here:
        #   strong UP move (>+threshold)   → SELL (overextended / take-profit signal)
        #   strong DOWN move (>-threshold) → BUY  (oversold / dip-accumulation signal)
        action = "SELL" if change > 0 else "BUY"
        candidates.append({
            "pair": pair,
            "price": float(info["price"]),
            "change_24h": change,
            "action": action,
        })

    if not candidates:
        return {"triggered": 0, "email_sent": False, "reason": "no threshold breaches"}

    # Sort by absolute move (most impactful first)
    candidates.sort(key=lambda x: abs(x["change_24h"]), reverse=True)

    # Generate AI rationale for the full set in ONE call
    rationales = await ai_market_rationale_batch(candidates, settings.mode)
    for c in candidates:
        c["rationale"] = rationales.get(c["pair"]) or f"- {c['action']} signal: {c['change_24h']:+.2f}% 24h move."

    # De-dup: only send email if signal set differs from last sent
    sig = _signal_signature(candidates)
    email_sent = False
    if sig != settings.last_email_signature:
        email_sent = await send_consolidated_email(candidates, settings)
        if email_sent:
            await db.settings.update_one(
                {"id": "default"},
                {"$set": {
                    "last_email_signature": sig,
                    "last_email_sent_at": datetime.now(timezone.utc).isoformat(),
                }},
            )
    else:
        logger.info(f"Signal set unchanged (sig={sig}); skipping email.")

    # Persist each signal as an Alert for the in-app feed
    now_iso = datetime.now(timezone.utc).isoformat()
    new_alert_docs = []
    for c in candidates:
        alert = Alert(
            pair=c["pair"], action=c["action"],
            current_price=c["price"], target_price=c["price"],
            change_pct=c["change_24h"], rationale=c["rationale"],
            mode=settings.mode, threshold=settings.threshold_pct,
            email_sent=email_sent,
        )
        new_alert_docs.append(alert.model_dump())
    if new_alert_docs:
        await db.alerts.insert_many(new_alert_docs)

    return {
        "triggered": len(candidates),
        "email_sent": email_sent,
        "signature": sig,
        "signals": candidates,
        "sent_at": now_iso if email_sent else None,
    }


# ---------- FastAPI app ----------
scheduler = AsyncIOScheduler()
SIGNAL_JOB_ID = "signal_check"

async def _scheduled_signal_job():
    try:
        await run_signal_check()
    except Exception as e:
        logger.error(f"Scheduled job error: {e}")

async def apply_scheduler_interval(minutes: int):
    """Reschedule the signal job to the given interval (clamped 1..1440 minutes)."""
    minutes = max(1, min(1440, int(minutes or 30)))
    try:
        scheduler.reschedule_job(SIGNAL_JOB_ID, trigger="interval", minutes=minutes)
    except Exception:
        scheduler.add_job(_scheduled_signal_job, "interval", minutes=minutes,
                          id=SIGNAL_JOB_ID, replace_existing=True)
    logger.info(f"Scheduler interval set to {minutes} min")
    return minutes

@asynccontextmanager
async def lifespan(app: FastAPI):
    s = await get_settings_doc()
    interval = max(1, int(s.check_interval_minutes or 30))
    scheduler.add_job(_scheduled_signal_job, "interval", minutes=interval,
                      id=SIGNAL_JOB_ID, replace_existing=True)
    scheduler.start()
    logger.info(f"Scheduler started — signal check every {interval} min")
    yield
    scheduler.shutdown(wait=False)
    client.close()

app = FastAPI(lifespan=lifespan)
api = APIRouter(prefix="/api")


# ---------- Routes ----------
@api.get("/")
async def root():
    return {"service": "AI Investment Assistant", "status": "online"}

@api.get("/supported-pairs")
async def supported_pairs():
    return {"pairs": SUPPORTED_PAIRS}

@api.get("/prices")
async def prices(pairs: Optional[str] = None):
    p_list = pairs.split(",") if pairs else SUPPORTED_PAIRS
    data = await get_all_prices(p_list)
    return {"prices": data, "fetched_at": datetime.now(timezone.utc).isoformat()}

@api.get("/assets")
async def list_assets():
    docs = await db.assets.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return docs

@api.post("/assets")
async def create_asset(body: AssetIn):
    if body.pair not in SUPPORTED_PAIRS:
        raise HTTPException(400, "Unsupported pair")
    if body.status == "CLOSED" and body.sell_price is None:
        raise HTTPException(400, "Sell price required when status is CLOSED")
    asset = Asset(**body.model_dump())
    await db.assets.insert_one(asset.model_dump())
    return asset

@api.put("/assets/{asset_id}")
async def update_asset(asset_id: str, body: AssetIn):
    if body.status == "CLOSED" and body.sell_price is None:
        raise HTTPException(400, "Sell price required when status is CLOSED")
    upd = body.model_dump()
    res = await db.assets.update_one({"id": asset_id}, {"$set": upd})
    if res.matched_count == 0:
        raise HTTPException(404, "Asset not found")
    doc = await db.assets.find_one({"id": asset_id}, {"_id": 0})
    return doc

@api.delete("/assets/{asset_id}")
async def delete_asset(asset_id: str):
    res = await db.assets.delete_one({"id": asset_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Asset not found")
    return {"ok": True}

@api.get("/portfolio")
async def portfolio_summary():
    assets = await db.assets.find({}, {"_id": 0}).to_list(1000)
    pairs = list({a["pair"] for a in assets if a["status"] == "ACTIVE"})
    prices_map = await get_all_prices(pairs) if pairs else {}

    rows = []
    total_cost = 0.0
    total_value = 0.0
    realized_pl = 0.0
    for a in assets:
        amt = float(a["amount"])
        bp = float(a["buy_price"])
        cost = amt * bp
        if a["status"] == "ACTIVE":
            cp_info = prices_map.get(a["pair"])
            cp = cp_info["price"] if cp_info else 0.0
            value = amt * cp
            pl = value - cost
            pl_pct = ((cp - bp) / bp * 100) if bp > 0 else 0.0
            total_cost += cost
            total_value += value
            change_24h = cp_info["change_24h"] if cp_info else 0.0
        else:
            sp = float(a.get("sell_price") or 0)
            value = amt * sp
            pl = value - cost
            pl_pct = ((sp - bp) / bp * 100) if bp > 0 else 0.0
            realized_pl += pl
            cp = sp
            change_24h = 0.0
        rows.append({
            **a,
            "current_price": cp,
            "current_value": value,
            "cost_basis": cost,
            "pl_abs": pl,
            "pl_pct": pl_pct,
            "change_24h": change_24h,
        })
    unrealized = total_value - total_cost
    total_pl_pct = (unrealized / total_cost * 100) if total_cost > 0 else 0.0
    return {
        "rows": rows,
        "summary": {
            "total_cost": total_cost,
            "total_value": total_value,
            "unrealized_pl": unrealized,
            "realized_pl": realized_pl,
            "total_pl_pct": total_pl_pct,
            "active_count": sum(1 for a in assets if a["status"] == "ACTIVE"),
            "closed_count": sum(1 for a in assets if a["status"] == "CLOSED"),
        },
    }

@api.get("/settings")
async def get_settings():
    s = await get_settings_doc()
    # Don't return resend_api_key in plain text - return masked
    d = s.model_dump()
    if d.get("resend_api_key"):
        d["resend_api_key_masked"] = d["resend_api_key"][:6] + "..." + d["resend_api_key"][-4:]
    else:
        d["resend_api_key_masked"] = ""
    d.pop("resend_api_key", None)
    return d

@api.put("/settings")
async def update_settings(body: dict):
    current = await get_settings_doc()
    update = current.model_dump()
    for k in ("mode", "threshold_pct", "recipient_email", "resend_api_key"):
        if k in body and body[k] not in (None, ""):
            update[k] = body[k]
        elif k in body and body[k] == "" and k in ("recipient_email", "resend_api_key"):
            update[k] = ""
    # interval (numeric, clamped)
    if "check_interval_minutes" in body and body["check_interval_minutes"] not in (None, ""):
        try:
            iv = int(body["check_interval_minutes"])
            update["check_interval_minutes"] = max(1, min(1440, iv))
        except (TypeError, ValueError):
            raise HTTPException(400, "check_interval_minutes must be an integer (1..1440)")
    # If threshold changes, reset the de-dup signature so the next check can email
    if "threshold_pct" in body and float(body["threshold_pct"]) != current.threshold_pct:
        update["last_email_signature"] = ""
    await db.settings.update_one({"id": "default"}, {"$set": update}, upsert=True)
    # Apply scheduler interval immediately if it changed
    if update.get("check_interval_minutes") != current.check_interval_minutes:
        await apply_scheduler_interval(update["check_interval_minutes"])
    return await get_settings()

@api.get("/alerts")
async def list_alerts(limit: int = 50):
    docs = await db.alerts.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return docs

@api.delete("/alerts")
async def clear_alerts():
    await db.alerts.delete_many({})
    # Also clear the email de-dup so the next check can email again
    await db.settings.update_one({"id": "default"}, {"$set": {"last_email_signature": ""}})
    return {"ok": True}

@api.post("/signals/check")
async def trigger_signal_check(force: bool = False):
    """Manually run a market signal scan. ?force=true bypasses the email de-dup."""
    if force:
        await db.settings.update_one({"id": "default"}, {"$set": {"last_email_signature": ""}})
    result = await run_signal_check()
    return result

@api.post("/ai/analyze")
async def ai_analyze(body: dict):
    pair = body.get("pair")
    mode = body.get("mode", "DAY_TRADER")
    if not pair:
        raise HTTPException(400, "pair required")
    prices_map = await get_all_prices([pair])
    pinfo = prices_map.get(pair)
    if not pinfo:
        raise HTTPException(400, "Price unavailable")
    if not EMERGENT_LLM_KEY:
        return {"analysis": f"AI offline. Current {pair} price: ${pinfo['price']:,.2f} (24h {pinfo['change_24h']:+.2f}%)"}
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"analyze-{uuid.uuid4().hex[:8]}",
            system_message=(
                "You are a concise crypto/gold market analyst. Provide a 4-bullet market view "
                "(trend, sentiment, key level, action bias). No markdown bold. Each bullet ≤20 words."
            ),
        ).with_model("gemini", "gemini-3-flash-preview")
        msg = UserMessage(text=(
            f"Pair: {pair}\nPrice: ${pinfo['price']:,.2f}\n24h change: {pinfo['change_24h']:+.2f}%\n"
            f"Mode: {mode} ({'short-term' if mode=='DAY_TRADER' else 'long-term macro'}). Analyze."
        ))
        chunks = []
        async for ev in chat.stream_message(msg):
            cls_name = type(ev).__name__
            if cls_name == "TextDelta":
                chunks.append(ev.content)
            elif cls_name == "StreamDone":
                break
        return {"analysis": "".join(chunks).strip(), "price": pinfo["price"], "change_24h": pinfo["change_24h"]}
    except Exception as e:
        logger.error(f"AI analyze error: {e}")
        raise HTTPException(500, "AI analysis failed")


@api.post("/assets/bulk")
async def bulk_create_assets(body: dict):
    """Bulk-create positions. Body: {items: [{pair, amount, buy_price?}]}.
    If buy_price omitted, uses current market price (so P&L starts at 0%)."""
    items = body.get("items") or []
    if not items:
        raise HTTPException(400, "items required")
    pairs = list({i["pair"] for i in items if i.get("pair") in SUPPORTED_PAIRS})
    prices_map = await get_all_prices(pairs)
    created = []
    skipped = []
    for it in items:
        pair = it.get("pair")
        amount = it.get("amount")
        if pair not in SUPPORTED_PAIRS or amount is None:
            skipped.append({"pair": pair, "reason": "unsupported or missing amount"})
            continue
        bp = it.get("buy_price")
        if bp is None:
            info = prices_map.get(pair)
            if not info:
                skipped.append({"pair": pair, "reason": "price unavailable"})
                continue
            bp = info["price"]
        asset = Asset(
            pair=pair, amount=float(amount), buy_price=float(bp),
            status="ACTIVE", sell_price=None, note=it.get("note", "imported"),
        )
        await db.assets.insert_one(asset.model_dump())
        created.append(asset.model_dump())
    return {"created": len(created), "skipped": skipped, "items": created}


@api.post("/email/test")
async def send_test_email():
    settings = await get_settings_doc()
    key = settings.resend_api_key or RESEND_API_KEY
    to = settings.recipient_email or DEFAULT_RECIPIENT
    if not key:
        raise HTTPException(400, "No Resend API key configured. Save your key in Settings.")
    if not to:
        raise HTTPException(400, "No recipient email configured.")
    try:
        resend.api_key = key
        html = f"""
        <table width="100%" style="font-family:'Courier New',monospace;background:#050505;color:#fff;padding:24px;">
          <tr><td style="border:1px solid #262626;padding:20px;">
            <h2 style="color:#F5D90A;margin:0 0 12px;letter-spacing:2px;">SENTINEL // TRADER · TEST EMAIL</h2>
            <p style="color:#A3A3A3;line-height:1.6;">Your Resend configuration is working. Real BUY/SELL alerts will arrive here whenever a position crosses your threshold.</p>
            <ul style="color:#fff;padding-left:18px;line-height:1.8;">
              <li>Mode: <strong>{settings.mode}</strong></li>
              <li>Threshold: <strong style="color:#F5D90A;">{settings.threshold_pct:.2f}%</strong></li>
              <li>Recipient: <strong>{to}</strong></li>
            </ul>
            <p style="font-size:10px;color:#525252;border-top:1px solid #262626;padding-top:12px;margin-top:16px;">
              Automated configuration test. No financial action required.
            </p>
          </td></tr>
        </table>
        """
        params = {
            "from": SENDER_EMAIL,
            "to": [to],
            "subject": "[TEST] Sentinel Trader — Resend configured ✓",
            "html": html,
        }
        result = await asyncio.to_thread(resend.Emails.send, params)
        return {"ok": True, "recipient": to, "email_id": result.get("id")}
    except Exception as e:
        logger.error(f"Test email failed: {e}")
        raise HTTPException(500, f"Failed to send: {e}")


app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)
