import json
import time
from datetime import datetime, time as dtime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo
import requests

DISK_CACHE_PATH = Path(__file__).resolve().parent.parent / "market_cache.json"
_http = requests.Session()
_http.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    }
)

# 인기 종목 한글명 매핑 (한국/미국 대표주)
KNOWN_NAMES: Dict[str, str] = {
    "005930.KS": "삼성전자",
    "000660.KS": "SK하이닉스",
    "035420.KS": "NAVER",
    "035720.KS": "카카오",
    "373220.KS": "LG에너지솔루션",
    "005380.KS": "현대차",
    "000270.KS": "기아",
    "068270.KS": "셀트리온",
    "105560.KS": "KB금융",
    "207940.KS": "삼성바이오로직스",
    "247540.KQ": "에코프로비엠",
    "086520.KQ": "에코프로",
    "NVDA": "NVIDIA",
    "AAPL": "Apple",
    "TSLA": "Tesla",
    "MSFT": "Microsoft",
    "AMZN": "Amazon",
    "GOOGL": "Alphabet",
    "META": "Meta",
    "AMD": "AMD",
    "PLTR": "Palantir",
    "NFLX": "Netflix",
    "QQQ": "Invesco QQQ",
    "SPY": "SPDR S&P 500",
}

POPULAR_CATALOG: List[Dict[str, str]] = [
    {"symbol": "005930.KS", "name": "삼성전자", "market": "KRX"},
    {"symbol": "000660.KS", "name": "SK하이닉스", "market": "KRX"},
    {"symbol": "035420.KS", "name": "NAVER", "market": "KRX"},
    {"symbol": "035720.KS", "name": "카카오", "market": "KRX"},
    {"symbol": "005380.KS", "name": "현대차", "market": "KRX"},
    {"symbol": "373220.KS", "name": "LG에너지솔루션", "market": "KRX"},
    {"symbol": "NVDA", "name": "NVIDIA", "market": "US"},
    {"symbol": "AAPL", "name": "Apple", "market": "US"},
    {"symbol": "TSLA", "name": "Tesla", "market": "US"},
    {"symbol": "MSFT", "name": "Microsoft", "market": "US"},
    {"symbol": "AMZN", "name": "Amazon", "market": "US"},
    {"symbol": "GOOGL", "name": "Alphabet", "market": "US"},
    {"symbol": "META", "name": "Meta", "market": "US"},
    {"symbol": "AMD", "name": "AMD", "market": "US"},
]

# 간단한 인메모리 캐시 (Yahoo Finance 호출 최소화)
_quote_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_chart_cache: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]] = {}
_fx_cache: Tuple[float, float] = (0.0, 1400.0)
_rate_limit_until: float = 0.0

QUOTE_TTL_OPEN_SEC = 5.0
QUOTE_TTL_CLOSED_SEC = 300.0
CHART_TTL_OPEN_SEC = 30.0
CHART_TTL_CLOSED_SEC = 300.0
FX_TTL_SEC = 120.0


def _load_disk_cache() -> None:
    try:
        if DISK_CACHE_PATH.exists():
            raw = json.loads(DISK_CACHE_PATH.read_text(encoding="utf-8"))
            for sym, entry in raw.get("quotes", {}).items():
                _quote_cache[sym] = (float(entry["ts"]), entry["data"])
            for k, entry in raw.get("charts", {}).items():
                sym, rk = k.split("|", 1)
                _chart_cache[(sym, rk)] = (float(entry["ts"]), entry["data"])
    except Exception:
        pass


def _save_disk_cache() -> None:
    try:
        payload = {
            "quotes": {s: {"ts": ts, "data": d} for s, (ts, d) in _quote_cache.items()},
            "charts": {f"{s}|{rk}": {"ts": ts, "data": d} for (s, rk), (ts, d) in _chart_cache.items()},
        }
        DISK_CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


_load_disk_cache()


def get_market_status(currency: str) -> Tuple[bool, str]:
    """거래소 정규장 운영 여부 반환 (KRX: 09:00~15:30 KST, US: 09:30~16:00 ET)."""
    if currency == "KRW":
        now_local = datetime.now(ZoneInfo("Asia/Seoul"))
        is_open = now_local.weekday() < 5 and dtime(9, 0) <= now_local.time() <= dtime(15, 30)
    else:
        now_local = datetime.now(ZoneInfo("America/New_York"))
        is_open = now_local.weekday() < 5 and dtime(9, 30) <= now_local.time() <= dtime(16, 0)
    return is_open, ("OPEN" if is_open else "CLOSED")

RANGE_CONFIG: Dict[str, Tuple[str, str]] = {
    "1D": ("1d", "5m"),
    "5D": ("5d", "15m"),
    "1M": ("1mo", "1d"),
    "3M": ("3mo", "1d"),
    "1Y": ("1y", "1d"),
    "10Y": ("10y", "1wk"),
    "MAX": ("max", "1mo"),
}


def _fetch_yahoo_v8(symbol: str, period: str = "5d", interval: str = "1d") -> Dict[str, Any]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    resp = _http.get(url, params={"range": period, "interval": interval}, timeout=8)
    resp.raise_for_status()
    payload = resp.json()
    results = payload.get("chart", {}).get("result") or []
    if not results:
        raise ValueError(f"종목 '{symbol}'의 시세 데이터를 찾을 수 없습니다.")
    return results[0]


def get_usd_krw_rate() -> float:
    global _fx_cache
    now = time.time()
    cached_at, cached_rate = _fx_cache
    if now - cached_at < FX_TTL_SEC:
        return cached_rate
    try:
        res = _fetch_yahoo_v8("KRW=X", period="5d", interval="1d")
        price = res.get("meta", {}).get("regularMarketPrice")
        if price and float(price) > 500:
            _fx_cache = (now, round(float(price), 2))
            return _fx_cache[1]
    except Exception:
        pass
    return cached_rate


def normalize_symbol(raw: str) -> str:
    s = raw.strip().upper()
    if s.isdigit() and len(s) == 6:
        return f"{s}.KS"
    return s


def _infer_currency(symbol: str, fast_currency: Optional[str]) -> str:
    if fast_currency:
        return fast_currency.upper()
    if symbol.endswith(".KS") or symbol.endswith(".KQ"):
        return "KRW"
    return "USD"


def get_quote(raw_symbol: str, force: bool = False) -> Dict[str, Any]:
    global _rate_limit_until
    symbol = normalize_symbol(raw_symbol)
    now = time.time()
    cached_entry = _quote_cache.get(symbol)
    if not force and cached_entry:
        ts, data = cached_entry
        ttl = QUOTE_TTL_OPEN_SEC if data.get("market_open") else QUOTE_TTL_CLOSED_SEC
        if now - ts < ttl:
            return data

    if now < _rate_limit_until and cached_entry:
        return cached_entry[1]

    try:
        res = _fetch_yahoo_v8(symbol, period="5d", interval="1d")
        meta = res.get("meta", {})
        ind = (res.get("indicators", {}).get("quote") or [{}])[0]
        closes = [c for c in (ind.get("close") or []) if c is not None]
        opens = [o for o in (ind.get("open") or []) if o is not None]
        highs = [h for h in (ind.get("high") or []) if h is not None]
        lows = [l for l in (ind.get("low") or []) if l is not None]
        vols = [v for v in (ind.get("volume") or []) if v is not None]

        price = meta.get("regularMarketPrice") or (closes[-1] if closes else None)
        if price is None:
            if cached_entry:
                return cached_entry[1]
            raise ValueError(f"종목 '{symbol}'의 시세 데이터를 찾을 수 없습니다.")
        price = float(price)

        day_open = float(opens[-1]) if opens else price
        day_high = float(meta.get("regularMarketDayHigh") or (highs[-1] if highs else price))
        day_low = float(meta.get("regularMarketDayLow") or (lows[-1] if lows else price))
        volume = int(meta.get("regularMarketVolume") or (vols[-1] if vols else 0))

        prev_close = float(meta.get("chartPreviousClose") or meta.get("previousClose") or (closes[-2] if len(closes) >= 2 else day_open))
        year_high = round(float(meta["fiftyTwoWeekHigh"]), 2) if meta.get("fiftyTwoWeekHigh") else None
        year_low = round(float(meta["fiftyTwoWeekLow"]), 2) if meta.get("fiftyTwoWeekLow") else None

        currency = _infer_currency(symbol, meta.get("currency"))
        market_open, market_status = get_market_status(currency)
        name = KNOWN_NAMES.get(symbol) or meta.get("shortName") or meta.get("longName") or symbol

        change = price - prev_close
        change_pct = (change / prev_close * 100.0) if prev_close else 0.0
        fx_rate = 1.0 if currency == "KRW" else get_usd_krw_rate()

        decimals = 0 if currency == "KRW" else 2
        quote = {
            "symbol": symbol,
            "name": name,
            "currency": currency,
            "market_open": market_open,
            "market_status": market_status,
            "price": round(price, decimals),
            "prev_close": round(prev_close, decimals),
            "change": round(change, decimals),
            "change_pct": round(change_pct, 2),
            "open": round(day_open, decimals),
            "high": round(day_high, decimals),
            "low": round(day_low, decimals),
            "volume": volume,
            "year_high": year_high,
            "year_low": year_low,
            "market_cap": None,
            "fx_rate": fx_rate,
            "price_krw": round(price * fx_rate),
            "updated_at": int(now),
        }
        _quote_cache[symbol] = (now, quote)
        _save_disk_cache()
        return quote
    except ValueError:
        raise
    except Exception as e:
        if "429" in str(e) or "Too Many Requests" in str(e):
            _rate_limit_until = time.time() + 45.0
        if cached_entry:
            return cached_entry[1]
        raise


def get_chart(raw_symbol: str, range_key: str = "1M") -> List[Dict[str, Any]]:
    global _rate_limit_until
    symbol = normalize_symbol(raw_symbol)
    rk = range_key.upper() if range_key.upper() in RANGE_CONFIG else "1M"
    now = time.time()
    cache_key = (symbol, rk)
    cached_entry = _chart_cache.get(cache_key)
    currency = "KRW" if symbol.endswith((".KS", ".KQ")) else "USD"
    market_open, _ = get_market_status(currency)
    ttl = CHART_TTL_OPEN_SEC if market_open else CHART_TTL_CLOSED_SEC
    if cached_entry:
        ts, data = cached_entry
        if now - ts < ttl:
            return data

    if now < _rate_limit_until and cached_entry:
        return cached_entry[1]

    try:
        period, interval = RANGE_CONFIG[rk]
        res = _fetch_yahoo_v8(symbol, period=period, interval=interval)
        ts_list = res.get("timestamp") or []
        if not ts_list and rk == "1D":
            res = _fetch_yahoo_v8(symbol, period="5d", interval="15m")
            ts_list = res.get("timestamp") or []

        ind = (res.get("indicators", {}).get("quote") or [{}])[0]
        opens = ind.get("open") or []
        highs = ind.get("high") or []
        lows = ind.get("low") or []
        closes = ind.get("close") or []
        vols = ind.get("volume") or []

        points: List[Dict[str, Any]] = []
        for i, ts_val in enumerate(ts_list):
            c = closes[i] if i < len(closes) else None
            if c is None:
                continue
            o = opens[i] if i < len(opens) and opens[i] is not None else c
            h = highs[i] if i < len(highs) and highs[i] is not None else c
            l = lows[i] if i < len(lows) and lows[i] is not None else c
            v = vols[i] if i < len(vols) and vols[i] is not None else 0
            points.append(
                {
                    "time": int(ts_val),
                    "open": round(float(o), 2),
                    "high": round(float(h), 2),
                    "low": round(float(l), 2),
                    "close": round(float(c), 2),
                    "volume": int(v),
                }
            )

        if not points:
            return cached_entry[1] if cached_entry else []

        _chart_cache[cache_key] = (now, points)
        _save_disk_cache()
        return points
    except Exception as e:
        if "429" in str(e) or "Too Many Requests" in str(e):
            _rate_limit_until = time.time() + 45.0
        if cached_entry:
            return cached_entry[1]
        raise


def search_symbols(query: str) -> List[Dict[str, str]]:
    q = query.strip()
    if not q:
        return POPULAR_CATALOG

    q_lower = q.lower()
    results = [
        item
        for item in POPULAR_CATALOG
        if q_lower in item["symbol"].lower() or q_lower in item["name"].lower()
    ]

    # 직접 티커 입력 지원 (예: PLTR, 000270)
    norm = normalize_symbol(q)
    if not any(r["symbol"] == norm for r in results):
        results.insert(
            0,
            {
                "symbol": norm,
                "name": KNOWN_NAMES.get(norm, f"{norm} (실시간 조회)"),
                "market": "KRX" if norm.endswith((".KS", ".KQ")) else "US",
            },
        )
    return results[:12]
