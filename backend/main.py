import asyncio
import json
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import database as db
from . import stock_service as stocks
from . import trading_engine as engine

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(title="실시간 모의주식 트레이딩 API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()


class OrderRequest(BaseModel):
    symbol: str
    side: str
    order_type: str = "MARKET"
    quantity: float
    target_price: float = 0.0


class WatchlistRequest(BaseModel):
    symbol: str
    name: Optional[str] = None


class ResetRequest(BaseModel):
    cash_krw: float = db.INITIAL_CASH_KRW


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/search")
def search(q: str = ""):
    return {"results": stocks.search_symbols(q)}


@app.get("/api/quote/{symbol}")
def quote(symbol: str, force: bool = False):
    try:
        return stocks.get_quote(symbol, force=force)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"시세 조회 오류: {e}")


@app.get("/api/chart/{symbol}")
def chart(symbol: str, range: str = "1M"):
    try:
        points = stocks.get_chart(symbol, range_key=range)
        return {"symbol": stocks.normalize_symbol(symbol), "range": range, "points": points}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"차트 조회 오류: {e}")


@app.get("/api/watchlist")
def get_watchlist():
    items = db.get_watchlist()
    enriched = []
    for item in items:
        try:
            q = stocks.get_quote(item["symbol"])
            enriched.append(
                {
                    "symbol": q["symbol"],
                    "name": item["name"] or q["name"],
                    "price": q["price"],
                    "currency": q["currency"],
                    "change": q["change"],
                    "change_pct": q["change_pct"],
                    "fx_rate": q["fx_rate"],
                }
            )
        except Exception:
            enriched.append(
                {
                    "symbol": item["symbol"],
                    "name": item["name"],
                    "price": 0,
                    "currency": "KRW" if item["symbol"].endswith((".KS", ".KQ")) else "USD",
                    "change": 0,
                    "change_pct": 0,
                    "fx_rate": 1400,
                }
            )
    return {"items": enriched}


@app.post("/api/watchlist")
def add_watchlist(req: WatchlistRequest):
    try:
        q = stocks.get_quote(req.symbol)
        db.add_to_watchlist(q["symbol"], req.name or q["name"])
        return {"ok": True, "symbol": q["symbol"], "name": q["name"]}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.delete("/api/watchlist/{symbol}")
def delete_watchlist(symbol: str):
    db.remove_from_watchlist(symbol)
    return {"ok": True}


@app.get("/api/portfolio")
def portfolio():
    return engine.get_portfolio_summary()


@app.post("/api/order")
def create_order(req: OrderRequest):
    try:
        return engine.place_order(
            raw_symbol=req.symbol,
            side=req.side,
            order_type=req.order_type,
            quantity=req.quantity,
            target_price=req.target_price,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"주문 처리 오류: {e}")


@app.get("/api/orders")
def list_orders():
    return {"orders": db.get_limit_orders()}


@app.delete("/api/orders/{order_id}")
def cancel_order(order_id: int):
    engine.cancel_limit_order(order_id)
    return {"ok": True}


@app.get("/api/transactions")
def list_transactions():
    return {"transactions": db.get_transactions()}


@app.post("/api/account/reset")
def reset_account(req: ResetRequest):
    if req.cash_krw < 100_000:
        raise HTTPException(status_code=400, detail="초기 자본금은 최소 100,000원 이상이어야 합니다.")
    return db.reset_account(req.cash_krw)


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.websocket("/ws/stream")
async def websocket_stream(websocket: WebSocket):
    await websocket.accept()
    state = {"symbol": "005930.KS", "sim": False, "active": True}

    async def receiver():
        try:
            while True:
                msg = await websocket.receive_text()
                data = json.loads(msg)
                if "symbol" in data and data["symbol"]:
                    state["symbol"] = stocks.normalize_symbol(data["symbol"])
                if "sim" in data:
                    state["sim"] = bool(data["sim"])
                if "active" in data:
                    state["active"] = bool(data["active"])
        except WebSocketDisconnect:
            pass
        except Exception:
            pass

    recv_task = asyncio.create_task(receiver())

    def build_snapshot(symbol: str):
        from concurrent.futures import ThreadPoolExecutor

        wl_items = db.get_watchlist()
        portfolio_data = engine.get_portfolio_summary()

        all_syms = {symbol} | {item["symbol"] for item in wl_items} | {h["symbol"] for h in portfolio_data["holdings"]}
        quotes_map = {}

        def fetch_one(sym: str):
            return sym, stocks.get_quote(sym)

        with ThreadPoolExecutor(max_workers=8) as pool:
            for sym, q in pool.map(fetch_one, all_syms):
                quotes_map[sym] = q

        quote = quotes_map.get(symbol) or stocks.get_quote(symbol)
        watchlist = []
        for item in wl_items:
            wq = quotes_map.get(item["symbol"])
            if not wq:
                continue
            watchlist.append(
                {
                    "symbol": wq["symbol"],
                    "name": item["name"] or wq["name"],
                    "price": wq["price"],
                    "currency": wq["currency"],
                    "change": wq["change"],
                    "change_pct": wq["change_pct"],
                    "fx_rate": wq["fx_rate"],
                }
            )

        return {"quote": quote, "watchlist": watchlist, "portfolio": portfolio_data}

    try:
        while True:
            if state["active"]:
                try:
                    payload = await asyncio.to_thread(build_snapshot, state["symbol"])
                    await websocket.send_json(payload)
                except Exception:
                    pass
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    finally:
        recv_task.cancel()


@app.get("/")
def index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))
