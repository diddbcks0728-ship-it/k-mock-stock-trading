from datetime import datetime
from typing import Any, Dict, List
from . import database as db
from . import stock_service as stocks


def _execute_fill(
    symbol: str,
    name: str,
    side: str,
    order_type: str,
    quantity: float,
    price_native: float,
    currency: str,
    fx_rate: float,
) -> Dict[str, Any]:
    if quantity <= 0:
        raise ValueError("주문 수량은 0보다 커야 합니다.")

    total_krw = round(quantity * price_native * fx_rate)
    now = datetime.now().isoformat(timespec="seconds")
    side = side.upper()

    with db.get_conn() as conn:
        acct = conn.execute("SELECT * FROM account WHERE id = 1").fetchone()
        cash_krw = float(acct["cash_krw"])
        holding = conn.execute("SELECT * FROM holdings WHERE symbol = ?", (symbol,)).fetchone()
        realized_pnl_krw = 0.0

        if side == "BUY":
            if cash_krw < total_krw:
                raise ValueError(
                    f"예수금이 부족합니다. (필요: {total_krw:,.0f}원, 보유: {cash_krw:,.0f}원)"
                )
            new_cash = cash_krw - total_krw
            if holding:
                old_qty = float(holding["quantity"])
                old_avg_native = float(holding["avg_price_native"])
                old_avg_krw = float(holding["avg_price_krw"])
                new_qty = old_qty + quantity
                new_avg_native = ((old_qty * old_avg_native) + (quantity * price_native)) / new_qty
                new_avg_krw = ((old_qty * old_avg_krw) + total_krw) / new_qty
                conn.execute(
                    """
                    UPDATE holdings
                    SET quantity = ?, avg_price_native = ?, avg_price_krw = ?, updated_at = ?
                    WHERE symbol = ?
                    """,
                    (new_qty, new_avg_native, new_avg_krw, now, symbol),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO holdings (symbol, name, currency, quantity, avg_price_native, avg_price_krw, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (symbol, name, currency, quantity, price_native, price_native * fx_rate, now),
                )
            conn.execute(
                "UPDATE account SET cash_krw = ?, updated_at = ? WHERE id = 1",
                (new_cash, now),
            )

        elif side == "SELL":
            if not holding or float(holding["quantity"]) < quantity:
                avail = float(holding["quantity"]) if holding else 0
                raise ValueError(f"보유 수량이 부족합니다. (보유: {avail:g}주)")

            old_qty = float(holding["quantity"])
            avg_krw = float(holding["avg_price_krw"])
            realized_pnl_krw = round((price_native * fx_rate - avg_krw) * quantity)
            new_qty = old_qty - quantity
            new_cash = cash_krw + total_krw

            if new_qty <= 1e-9:
                conn.execute("DELETE FROM holdings WHERE symbol = ?", (symbol,))
            else:
                conn.execute(
                    "UPDATE holdings SET quantity = ?, updated_at = ? WHERE symbol = ?",
                    (new_qty, now, symbol),
                )
            conn.execute(
                "UPDATE account SET cash_krw = ?, updated_at = ? WHERE id = 1",
                (new_cash, now),
            )
        else:
            raise ValueError("주문 방향은 BUY 또는 SELL이어야 합니다.")

        cur = conn.execute(
            """
            INSERT INTO transactions
                (symbol, name, side, order_type, quantity, price_native, currency, fx_rate, total_krw, realized_pnl_krw, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                symbol,
                name,
                side,
                order_type,
                quantity,
                price_native,
                currency,
                fx_rate,
                total_krw,
                realized_pnl_krw,
                now,
            ),
        )
        conn.commit()
        tx_id = cur.lastrowid

    return {
        "status": "FILLED",
        "tx_id": tx_id,
        "symbol": symbol,
        "name": name,
        "side": side,
        "order_type": order_type,
        "quantity": quantity,
        "price_native": price_native,
        "currency": currency,
        "fx_rate": fx_rate,
        "total_krw": total_krw,
        "realized_pnl_krw": realized_pnl_krw,
    }


def place_order(
    raw_symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    target_price: float = 0.0,
) -> Dict[str, Any]:
    quote = stocks.get_quote(raw_symbol, force=True)
    symbol = quote["symbol"]
    name = quote["name"]
    currency = quote["currency"]
    price_native = float(quote["price"])
    fx_rate = float(quote["fx_rate"])
    side_up = side.upper()
    otype_up = order_type.upper()

    if otype_up == "MARKET":
        return _execute_fill(
            symbol=symbol,
            name=name,
            side=side_up,
            order_type="MARKET",
            quantity=quantity,
            price_native=price_native,
            currency=currency,
            fx_rate=fx_rate,
        )

    if otype_up == "LIMIT":
        if target_price <= 0:
            raise ValueError("지정가 주문 가격은 0보다 커야 합니다.")

        # 현재가가 이미 지정가 조건을 만족하면 즉시 체결
        if (side_up == "BUY" and price_native <= target_price) or (
            side_up == "SELL" and price_native >= target_price
        ):
            return _execute_fill(
                symbol=symbol,
                name=name,
                side=side_up,
                order_type="LIMIT",
                quantity=quantity,
                price_native=price_native,
                currency=currency,
                fx_rate=fx_rate,
            )

        # 미체결 주문 등록 (예수금/수량 사전 검증)
        if side_up == "BUY":
            est_krw = round(quantity * target_price * fx_rate)
            acct = db.get_account()
            if acct["cash_krw"] < est_krw:
                raise ValueError(
                    f"예수금이 부족합니다. (예상 필요: {est_krw:,.0f}원, 보유: {acct['cash_krw']:,.0f}원)"
                )
        elif side_up == "SELL":
            holding = db.get_holding(symbol)
            avail = float(holding["quantity"]) if holding else 0
            if avail < quantity:
                raise ValueError(f"보유 수량이 부족합니다. (보유: {avail:g}주)")

        now = datetime.now().isoformat(timespec="seconds")
        with db.get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO limit_orders
                    (symbol, name, side, quantity, target_price_native, currency, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'OPEN', ?)
                """,
                (symbol, name, side_up, quantity, target_price, currency, now),
            )
            conn.commit()
            order_id = cur.lastrowid

        return {
            "status": "OPEN",
            "order_id": order_id,
            "symbol": symbol,
            "name": name,
            "side": side_up,
            "order_type": "LIMIT",
            "quantity": quantity,
            "target_price_native": target_price,
            "currency": currency,
        }

    raise ValueError("주문 유형은 MARKET 또는 LIMIT이어야 합니다.")


def cancel_limit_order(order_id: int) -> None:
    with db.get_conn() as conn:
        conn.execute(
            "UPDATE limit_orders SET status = 'CANCELLED' WHERE id = ? AND status = 'OPEN'",
            (order_id,),
        )
        conn.commit()


def process_open_limit_orders() -> List[Dict[str, Any]]:
    open_orders = db.get_limit_orders(status="OPEN")
    filled: List[Dict[str, Any]] = []
    for order in open_orders:
        try:
            quote = stocks.get_quote(order["symbol"])
            cur_price = float(quote["price"])
            target = float(order["target_price_native"])
            side = order["side"]
            should_fill = (side == "BUY" and cur_price <= target) or (
                side == "SELL" and cur_price >= target
            )
            if should_fill:
                res = _execute_fill(
                    symbol=order["symbol"],
                    name=order["name"],
                    side=side,
                    order_type="LIMIT",
                    quantity=float(order["quantity"]),
                    price_native=cur_price,
                    currency=quote["currency"],
                    fx_rate=float(quote["fx_rate"]),
                )
                now = datetime.now().isoformat(timespec="seconds")
                with db.get_conn() as conn:
                    conn.execute(
                        "UPDATE limit_orders SET status = 'FILLED', filled_at = ? WHERE id = ?",
                        (now, order["id"]),
                    )
                    conn.commit()
                filled.append(res)
        except Exception:
            continue
    return filled


def get_portfolio_summary() -> Dict[str, Any]:
    process_open_limit_orders()
    acct = db.get_account()
    raw_holdings = db.get_holdings()
    fx_rate = stocks.get_usd_krw_rate()

    enriched_holdings: List[Dict[str, Any]] = []
    stock_value_krw = 0.0
    total_cost_krw = 0.0

    for h in raw_holdings:
        sym = h["symbol"]
        qty = float(h["quantity"])
        avg_native = float(h["avg_price_native"])
        avg_krw = float(h["avg_price_krw"])
        try:
            q = stocks.get_quote(sym)
            cur_native = float(q["price"])
            cur_fx = float(q["fx_rate"])
            day_change_pct = float(q["change_pct"])
        except Exception:
            cur_native = avg_native
            cur_fx = 1.0 if h["currency"] == "KRW" else fx_rate
            day_change_pct = 0.0

        val_krw = round(qty * cur_native * cur_fx)
        cost_krw = round(qty * avg_krw)
        pnl_krw = val_krw - cost_krw
        pnl_pct = round((pnl_krw / cost_krw * 100.0), 2) if cost_krw > 0 else 0.0

        stock_value_krw += val_krw
        total_cost_krw += cost_krw

        enriched_holdings.append(
            {
                "symbol": sym,
                "name": h["name"],
                "currency": h["currency"],
                "quantity": qty,
                "avg_price_native": round(avg_native, 0 if h["currency"] == "KRW" else 2),
                "current_price_native": round(cur_native, 0 if h["currency"] == "KRW" else 2),
                "day_change_pct": day_change_pct,
                "valuation_krw": val_krw,
                "cost_krw": cost_krw,
                "pnl_krw": pnl_krw,
                "pnl_pct": pnl_pct,
            }
        )

    cash_krw = round(float(acct["cash_krw"]))
    initial_cash = round(float(acct["initial_cash_krw"]))
    total_assets_krw = cash_krw + round(stock_value_krw)
    total_pnl_krw = total_assets_krw - initial_cash
    total_return_pct = round((total_pnl_krw / initial_cash * 100.0), 2) if initial_cash > 0 else 0.0

    return {
        "cash_krw": cash_krw,
        "initial_cash_krw": initial_cash,
        "stock_value_krw": round(stock_value_krw),
        "total_assets_krw": total_assets_krw,
        "total_pnl_krw": total_pnl_krw,
        "total_return_pct": total_return_pct,
        "usd_krw_rate": fx_rate,
        "holdings": enriched_holdings,
    }
