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
async def fetch_crypto_prices(symbols: List[str]) -> Dict[str, Dict[str, float]]:
    """Returns {SYM: {price, change_24h}}. Returns ("RATE_LIMITED", {}) tuple-style via raise on 429."""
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
        tasks = [fetch_crypto_prices(crypto_syms), fetch_gold_price()]
        res = await asyncio.gather(*tasks, return_exceptions=True)
        crypto = res[0] if isinstance(res[0], dict) else {}
        gold = res[1] if isinstance(res[1], dict) else None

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


# ---------- AI Rationale ----------
async def ai_signal_rationale(pair: str, current_price: float, buy_price: float,
                              change_pct: float, action: str, mode: str) -> str:
    if not EMERGENT_LLM_KEY:
        return f"{action} signal: {pair} moved {change_pct:+.2f}% from entry. Threshold-based recommendation in {mode} mode."
    try:
        sys_msg = (
            "You are a concise crypto/gold market analyst. Output ONLY 3 bullet points "
            "(use '- ' prefix, no markdown bold) explaining the BUY/SELL signal rationale. "
            "Reference current trend, sentiment context, and risk note. Keep total under 80 words. "
            "Do NOT include disclaimers."
        )
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"signal-{pair}-{uuid.uuid4().hex[:8]}",
            system_message=sys_msg,
        ).with_model("gemini", "gemini-3-flash-preview")

        prompt = (
            f"Asset: {pair}\nCurrent Price: ${current_price:,.2f}\n"
            f"Entry Price: ${buy_price:,.2f}\nChange: {change_pct:+.2f}%\n"
            f"Action: {action}\nMode: {mode} ({'short-term 15m/1h/4h' if mode=='DAY_TRADER' else 'daily/weekly macro'})\n"
            "Generate 3-bullet rationale."
        )
        chunks = []
        async for ev in chat.stream_message(UserMessage(text=prompt)):
            cls_name = type(ev).__name__
            if cls_name == "TextDelta":
                chunks.append(ev.content)
            elif cls_name == "StreamDone":
                break
        text = "".join(chunks).strip()
        return text or f"{action} signal at {change_pct:+.2f}% threshold breach."
    except Exception as e:
        logger.error(f"AI rationale error: {e}")
        return f"{action} signal: {pair} moved {change_pct:+.2f}% from entry. (AI offline)"


# ---------- Email ----------
def build_email_html(alert: Alert, mode: str) -> str:
    color = "#00E676" if alert.action == "BUY" else "#FF3B30"
    rationale_html = "".join(
        f"<li style='margin:4px 0;'>{line.lstrip('- ').strip()}</li>"
        for line in alert.rationale.splitlines() if line.strip()
    )
    rr = "1 : 2" if alert.action == "BUY" else "1 : 1.5"
    return f"""
    <table width="100%" cellpadding="0" cellspacing="0" style="font-family:'Courier New',monospace;background:#050505;color:#fff;padding:24px;">
      <tr><td style="border:1px solid #262626;padding:20px;">
        <h2 style="color:{color};margin:0 0 8px;letter-spacing:2px;">{alert.action} SIGNAL — {alert.pair}</h2>
        <p style="color:#A3A3A3;margin:0 0 16px;font-size:12px;letter-spacing:1px;">MODE: {mode}</p>
        <table style="width:100%;border-collapse:collapse;margin-bottom:16px;">
          <tr><td style="padding:6px 0;color:#A3A3A3;">Current Price</td><td style="text-align:right;color:#fff;">${alert.current_price:,.2f}</td></tr>
          <tr><td style="padding:6px 0;color:#A3A3A3;">Entry / Target</td><td style="text-align:right;color:#fff;">${alert.target_price:,.2f}</td></tr>
          <tr><td style="padding:6px 0;color:#A3A3A3;">Change</td><td style="text-align:right;color:{color};">{alert.change_pct:+.2f}%</td></tr>
          <tr><td style="padding:6px 0;color:#A3A3A3;">Threshold</td><td style="text-align:right;color:#F5D90A;">{alert.threshold:.2f}%</td></tr>
          <tr><td style="padding:6px 0;color:#A3A3A3;">Risk / Reward</td><td style="text-align:right;color:#F5D90A;">{rr}</td></tr>
        </table>
        <h3 style="color:#F5D90A;font-size:13px;letter-spacing:1px;margin:0 0 8px;">CATALYST</h3>
        <ul style="color:#fff;padding-left:18px;margin:0 0 16px;">{rationale_html}</ul>
        <p style="font-size:10px;color:#525252;border-top:1px solid #262626;padding-top:12px;margin:0;">
          DISCLAIMER: This is an automated algorithmic signal. Not financial advice. Crypto and gold markets are highly volatile. Do your own research.
        </p>
      </td></tr>
    </table>
    """

async def send_alert_email(alert: Alert, settings: Settings) -> bool:
    key = settings.resend_api_key or RESEND_API_KEY
    to = settings.recipient_email or DEFAULT_RECIPIENT
    if not key or not to:
        logger.warning("Resend key or recipient not configured. Skipping email.")
        return False
    try:
        resend.api_key = key
        params = {
            "from": SENDER_EMAIL,
            "to": [to],
            "subject": f"[{alert.action}] {alert.pair} — {alert.change_pct:+.2f}% threshold hit",
            "html": build_email_html(alert, settings.mode),
        }
        await asyncio.to_thread(resend.Emails.send, params)
        return True
    except Exception as e:
        logger.error(f"Email send failed: {e}")
        return False


# ---------- Signal check core ----------
async def run_signal_check() -> List[Alert]:
    from datetime import timedelta
    settings = await get_settings_doc()
    assets = await db.assets.find({"status": "ACTIVE"}, {"_id": 0}).to_list(1000)
    if not assets:
        return []
    pairs = list({a["pair"] for a in assets})
    prices = await get_all_prices(pairs)
    new_alerts: List[Alert] = []

    # Batch-fetch recent alerts (last 30 min) once; build in-memory lookup
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
    recent = await db.alerts.find(
        {"created_at": {"$gte": cutoff}}, {"_id": 0}
    ).to_list(1000)
    alert_lookup: Dict[tuple, str] = {}
    for al in recent:
        key = (al["pair"], al["action"])
        if key not in alert_lookup or al["created_at"] > alert_lookup[key]:
            alert_lookup[key] = al["created_at"]

    for a in assets:
        pair = a["pair"]
        price_info = prices.get(pair)
        if not price_info:
            continue
        cp = price_info["price"]
        bp = float(a["buy_price"])
        if bp <= 0:
            continue
        change = ((cp - bp) / bp) * 100
        if abs(change) < settings.threshold_pct:
            continue
        action = "SELL" if change > 0 else "BUY"

        # de-dupe via in-memory lookup
        if (pair, action) in alert_lookup:
            continue

        rationale = await ai_signal_rationale(pair, cp, bp, change, action, settings.mode)
        alert = Alert(
            pair=pair, action=action, current_price=cp, target_price=bp,
            change_pct=change, rationale=rationale, mode=settings.mode,
            threshold=settings.threshold_pct,
        )
        sent = await send_alert_email(alert, settings)
        alert.email_sent = sent
        await db.alerts.insert_one(alert.model_dump())
        new_alerts.append(alert)
        alert_lookup[(pair, action)] = alert.created_at  # prevent re-trigger in same run
    return new_alerts


# ---------- FastAPI app ----------
scheduler = AsyncIOScheduler()

@asynccontextmanager
async def lifespan(app: FastAPI):
    async def job():
        try:
            await run_signal_check()
        except Exception as e:
            logger.error(f"Scheduled job error: {e}")
    scheduler.add_job(job, "interval", minutes=5, id="signal_check", replace_existing=True)
    scheduler.start()
    logger.info("Scheduler started — signal check every 5 min")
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
    await db.settings.update_one({"id": "default"}, {"$set": update}, upsert=True)
    return await get_settings()

@api.get("/alerts")
async def list_alerts(limit: int = 50):
    docs = await db.alerts.find({}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return docs

@api.delete("/alerts")
async def clear_alerts():
    await db.alerts.delete_many({})
    return {"ok": True}

@api.post("/signals/check")
async def trigger_signal_check():
    alerts = await run_signal_check()
    return {"triggered": len(alerts), "alerts": [a.model_dump() for a in alerts]}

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
