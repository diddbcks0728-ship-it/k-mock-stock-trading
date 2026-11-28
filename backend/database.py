import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "trading.db"
INITIAL_CASH_KRW = 100_000_000.0  # 1억 원


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS account (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                cash_krw REAL NOT NULL,
                initial_cash_krw REAL NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS holdings (
                symbol TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                currency TEXT NOT NULL,
                quantity REAL NOT NULL,
                avg_price_native REAL NOT NULL,
                avg_price_krw REAL NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                name TEXT NOT NULL,
                side TEXT NOT NULL, -- BUY or SELL
                order_type TEXT NOT NULL, -- MARKET or LIMIT
                quantity REAL NOT NULL,
                price_native REAL NOT NULL,
                currency TEXT NOT NULL,
                fx_rate REAL NOT NULL,
                total_krw REAL NOT NULL,
                realized_pnl_krw REAL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS limit_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                name TEXT NOT NULL,
                side TEXT NOT NULL, -- BUY or SELL
                quantity REAL NOT NULL,
                target_price_native REAL NOT NULL,
                currency TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'OPEN', -- OPEN, FILLED, CANCELLED
                created_at TEXT NOT NULL,
                filled_at TEXT
            );

            CREATE TABLE IF NOT EXISTS watchlist (
                symbol TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                added_at TEXT NOT NULL
            );
            """
        )

        row = conn.execute("SELECT id FROM account WHERE id = 1").fetchone()
        if not row:
            now = datetime.now().isoformat(timespec="seconds")
            conn.execute(
                "INSERT INTO account (id, cash_krw, initial_cash_krw, updated_at) VALUES (1, ?, ?, ?)",
                (INITIAL_CASH_KRW, INITIAL_CASH_KRW, now),
            )

        wl_count = conn.execute("SELECT COUNT(*) AS cnt FROM watchlist").fetchone()["cnt"]
        if wl_count == 0:
            now = datetime.now().isoformat(timespec="seconds")
            defaults = [
                ("005930.KS", "삼성전자"),
                ("000660.KS", "SK하이닉스"),
                ("035420.KS", "NAVER"),
                ("NVDA", "NVIDIA"),
                ("AAPL", "Apple"),
                ("TSLA", "Tesla"),
                ("MSFT", "Microsoft"),
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO watchlist (symbol, name, added_at) VALUES (?, ?, ?)",
                [(s, n, now) for s, n in defaults],
            )
        conn.commit()


def get_account() -> Dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM account WHERE id = 1").fetchone()
        return dict(row)


def reset_account(cash_krw: float = INITIAL_CASH_KRW) -> Dict[str, Any]:
    now = datetime.now().isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute("DELETE FROM holdings")
        conn.execute("DELETE FROM transactions")
        conn.execute("DELETE FROM limit_orders")
        conn.execute(
            "UPDATE account SET cash_krw = ?, initial_cash_krw = ?, updated_at = ? WHERE id = 1",
            (cash_krw, cash_krw, now),
        )
        conn.commit()
    return get_account()


def get_holdings() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM holdings WHERE quantity > 0 ORDER BY symbol").fetchall()
        return [dict(r) for r in rows]


def get_holding(symbol: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM holdings WHERE symbol = ?", (symbol,)).fetchone()
        return dict(row) if row else None


def get_transactions(limit: int = 100) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM transactions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_limit_orders(status: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM limit_orders WHERE status = ? ORDER BY id DESC", (status,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM limit_orders ORDER BY id DESC LIMIT 100").fetchall()
        return [dict(r) for r in rows]


def get_watchlist() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM watchlist ORDER BY added_at ASC").fetchall()
        return [dict(r) for r in rows]


def add_to_watchlist(symbol: str, name: str) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO watchlist (symbol, name, added_at) VALUES (?, ?, ?)",
            (symbol.upper(), name, now),
        )
        conn.commit()


def remove_from_watchlist(symbol: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol.upper(),))
        conn.commit()
