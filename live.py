#!/usr/bin/env python3
"""Live paper runner: predicted.gg hot prediction markets (price from
/v1/assets/hot) -> calibration/Kelly strategy -> POST /v1/orders.
Usage: python3 live.py [--once]"""
import os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from venue import Venue
import strategy as S

def fetch_markets(venue):
    code, data = venue.call("GET", "/v1/assets/hot?class=prediction")
    markets = []
    for it in data.get("items", []):
        a = it.get("asset", {}); syms = a.get("symbols", [])
        yes = next((s for s in syms if "_YES." in s), syms[0] if syms else None)
        if not yes or not it.get("price"):
            continue
        markets.append((yes, S.Market(
            id=yes, question=a.get("name", yes), category="prediction",
            price_yes=float(it["price"]), spread=0.02,
            volume_24h=float(it.get("trades_24h", 0) or 0), hours_to_close=72)))
    return markets

def run_once(agent, venue):
    for sym, m in fetch_markets(venue):
        # momentum signal from price vs price_before if present is handled
        # upstream; default signals = no edge -> skip (calibration guard)
        pos = agent.consider(m)
        if pos:
            qty = max(5, round(pos.stake / max(pos.entry_price, 0.01), 2))
            code, resp = venue.place_order(sym, "prediction", "buy", qty=str(qty))
            S.log({"type": "venue_order", "symbol": sym, "qty": qty, "http": code,
                   "order_id": resp.get("order", {}).get("id")})
            print(sym, qty, code)

if __name__ == "__main__":
    agent, venue = S.Agent(), Venue("PREDICTIONS_KEY")
    run_once(agent, venue)
    while "--once" not in sys.argv:
        time.sleep(3600); run_once(agent, venue)
