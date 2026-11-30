
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pathlib import Path
from datetime import datetime, timezone
import httpx

app = FastAPI(title="BTC CLOUD AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

def ema(values, period):
    k = 2 / (period + 1)
    result = values[0]
    for value in values[1:]:
        result = value * k + result * (1 - k)
    return result

def calculate_rsi(closes, period=14):
    changes = [closes[i] - closes[i-1]
               for i in range(1, len(closes))]
    gains = [max(x, 0) for x in changes[-period:]]
    losses = [max(-x, 0) for x in changes[-period:]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100
    return 100 - (100 / (1 + avg_gain / avg_loss))

@app.get("/api/health")
async def health():
    return {"status": "ok"}

@app.get("/api/status")
async def status():
    return {
        "storage": "memory",
        "real_trading": False,
        "last_update": datetime.now(timezone.utc).isoformat()
    }

@app.get("/api/analysis/{interval}")
async def analysis(interval: str):
    allowed = ["5m", "15m", "1h", "4h"]

    if interval not in allowed:
        return {"error": "Invalid timeframe"}

    try:
        url = "https://api.binance.com/api/v3/klines"

        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                url,
                params={
                    "symbol": "BTCUSDT",
                    "interval": interval,
                    "limit": 100
                }
            )
            response.raise_for_status()
            candles = response.json()

        closes = [float(c[4]) for c in candles]
        price = closes[-1]

        ema20 = ema(closes, 20)
        ema50 = ema(closes, 50)
        rsi = calculate_rsi(closes)

        macd_values = [
            ema(closes[:i+1], 12) -
            ema(closes[:i+1], 26)
            for i in range(25, len(closes))
        ]

        macd = macd_values[-1]
        signal_line = ema(macd_values, 9)

        signal = "WAIT"

        if price > ema20 > ema50 and rsi > 50 and macd > signal_line:
            signal = "BUY"
        elif price < ema20 < ema50 and rsi < 50 and macd < signal_line:
            signal = "SELL"

        return {
            "analysis": {
                "symbol": "BTCUSDT",
                "interval": interval,
                "price": round(price, 2),
                "signal": signal,
                "rsi": round(rsi, 2),
                "ema20": round(ema20, 2),
                "ema50": round(ema50, 2),
                "macd": round(macd, 4),
                "macd_signal": round(signal_line, 4),
                "last_update": datetime.now(timezone.utc).isoformat(),
                "source": "Binance",
                "real_trading": False
            }
        }

    except Exception as e:
        return {
            "analysis": {
                "error": str(e),
                "signal": "WAIT"
            }
        }

@app.get("/")
async def home():
    file_path = Path(__file__).resolve().parent.parent / "static" / "index.html"
    return FileResponse(file_path)
