import asyncio, logging, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from . import binance, signals, db, paper, telegram
log = logging.getLogger("btc-cloud-ai")
clients: set[WebSocket] = set()
state = {"last_signal": None, "trades": [], "last_update": None, "error": None}

async def build(interval):
    c = await binance.klines(interval)
    fut = await binance.futures_data()
    try: book = await binance.order_book()
    except Exception: book = None
    return {"interval": interval, "candles": c[-300:], "futures": fut, "book": book, "analysis": signals.analyze(c, fut, book)}

async def tick():
    d = await build("15m"); a = d["analysis"]
    for t in state["trades"]:
        if t["status"] == "OPEN":
            before = (t["status"], t["targets_hit"]); paper.update(t, d["candles"])
            if (t["status"], t["targets_hit"]) != before:
                await db.save_trade(t)
                if t["status"] == "CLOSED": await telegram.send(f"BTC CLOUD AI paper trade closed: {t['side']} {t['result']} PnL {t['pnl']:+.2f} USDT")
    if a["signal"] != state["last_signal"] and a.get("price"):
        state["last_signal"] = a["signal"]
        await db.save_signal({**a, "interval": "15m", "levels": None})
        await telegram.send(telegram.fmt_signal(a))
    if a["signal"] in ("BUY", "SELL") and not any(t["status"] == "OPEN" for t in state["trades"]):
        t = paper.open_trade(a); state["trades"].append(t); await db.save_trade(t)
    state["last_update"], state["error"] = a["timestamp"], None
    for ws in list(clients):
        try: await ws.send_json(d)
        except Exception: clients.discard(ws)

async def worker():
    while True:  # never dies: any failure is logged and retried
        try: await tick()
        except Exception as ex: state["error"] = str(ex)[:200]; log.warning("tick failed: %s", ex)
        await asyncio.sleep(15)

@asynccontextmanager
async def lifespan(app):
    await db.init(); state["trades"] = await db.load_trades()
    s = await db.load_signals(1); state["last_signal"] = s[0]["signal"] if s else None
    t = asyncio.create_task(worker()); yield; t.cancel()

app = FastAPI(title="BTC CLOUD AI", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","), allow_methods=["GET"], allow_headers=["*"])

@app.get("/api/health")
async def health(): return {"status": "ok"}

@app.get("/api/status")
async def status():
    return {"storage": "postgresql" if db.persistent else "memory (NOT persistent)", "telegram": bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")),
            "last_update": state["last_update"], "error": state["error"], "real_trading": False}

@app.get("/api/analysis/{interval}")
async def analysis(interval: str):
    if interval not in binance.INTERVALS: raise HTTPException(400, "bad interval")
    try: return await build(interval)
    except Exception as ex: raise HTTPException(502, f"Market data unavailable: {ex}")

@app.get("/api/signals")
async def get_signals(): return await db.load_signals(30)

@app.get("/api/trades")
async def get_trades(): return state["trades"][::-1][:50]

@app.get("/api/stats")
async def get_stats(): return paper.stats(state["trades"])

@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept(); clients.add(sock)
    try:
        while True: await sock.receive_text()
    except WebSocketDisconnect: clients.discard(sock)

_static = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.isdir(_static): app.mount("/", StaticFiles(directory=_static, html=True), name="static")
