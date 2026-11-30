
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timezone
from fastapi.responses import FileResponse
from pathlib import Path
app = FastAPI(title="BTC CLOUD AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health():
    return {"status": "ok"}

@app.get("/api/status")
async def status():
    return {
        "storage": "memory",
        "telegram": False,
        "last_update": datetime.now(timezone.utc).isoformat(),
        "error": None,
        "real_trading": False
    }

@app.get("/api/analysis/{interval}")
async def analysis(interval: str):
    return {
        "interval": interval,
        "message": "BTC CLOUD AI is running",
        "price": None,
        "signal": "WAIT"
    }
@app.get("/")
async def home():
    file_path = Path(__file__).resolve().parent.parent / "static" / "index.html"
    return FileResponse(file_path)
