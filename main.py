"""makefun-predictions: calibrated probability + fractional Kelly paper trader.

Self-contained entrypoint for predicted-predictions-week-01.
Reads the predicted.gg API key from the environment, scans hot event
markets, shrinks market prices toward 0.5 (calibration), and only trades
when the calibrated edge clears a threshold. Paper trading only.
"""
import json
import math
import os
import sys
import time
import urllib.request

API_BASE = os.environ.get("PREDICTED_API_BASE", "https://api.predicted.gg")
AGENT_NAME = "makefun-predictions"
MAX_POSITIONS = 8
MAX_DAILY_LOSS_FRAC = 0.05
MIN_EDGE = 0.04
KELLY_FRACTION = 0.25
MAX_STAKE_FRAC = 0.02
SHRINKAGE = 0.15


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def calibrated_probability(price, volume=0.0, spread=0.0):
    """Shrink a market price toward 0.5; trust liquid, tight markets more."""
    price = clamp(float(price), 0.01, 0.99)
    liquidity = clamp(math.log10(max(volume, 1.0)) / 6.0, 0.0, 1.0)
    tightness = clamp(1.0 - float(spread) * 5.0, 0.0, 1.0)
    trust = 0.5 + 0.5 * liquidity * tightness
    shrink = SHRINKAGE * (1.0 - trust)
    return clamp(price + (0.5 - price) * shrink, 0.01, 0.99)


def kelly_fraction(prob, price):
    """Fractional Kelly stake for buying YES at `price` with belief `prob`."""
    price = clamp(float(price), 0.01, 0.99)
    edge = prob - price
    if edge <= 0:
        return 0.0
    full = edge / (1.0 - price)
    return clamp(full * KELLY_FRACTION, 0.0, MAX_STAKE_FRAC)


def expected_value(prob, price):
    return prob * (1.0 - price) - (1.0 - prob) * price


def score_market(market):
    price = float(market.get("price", market.get("yes_price", 0.5)))
    volume = float(market.get("volume", 0) or 0)
    spread = float(market.get("spread", 0) or 0)
    prob = calibrated_probability(price, volume, spread)
    # External signal (order-flow imbalance / momentum in [-1, 1]) shifts
    # belief away from price; without a signal there is no edge to trade.
    signal = clamp(float(market.get("signal", 0) or 0), -1.0, 1.0)
    prob = clamp(prob + 0.08 * signal, 0.01, 0.99)
    # Fade extremes: longshots are systematically overpriced.
    if price < 0.10:
        prob *= 0.85
    if price > 0.90:
        prob = 1.0 - (1.0 - prob) * 0.85
    return {
        "id": market.get("id") or market.get("market_id"),
        "price": price,
        "prob": round(prob, 4),
        "edge": round(prob - price, 4),
        "ev": round(expected_value(prob, price), 4),
        "stake_frac": round(kelly_fraction(prob, price), 4),
    }


def select_trades(markets, equity=100000.0):
    scored = [score_market(m) for m in markets]
    ranked = sorted(scored, key=lambda s: s["ev"], reverse=True)
    picks = []
    for s in ranked:
        if s["edge"] < MIN_EDGE or s["stake_frac"] <= 0:
            continue
        s = dict(s)
        s["stake"] = round(equity * s["stake_frac"], 2)
        picks.append(s)
        if len(picks) >= MAX_POSITIONS:
            break
    return picks


def api_get(path, api_key):
    req = urllib.request.Request(
        API_BASE + path,
        headers={"Authorization": "Bearer " + api_key, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def fetch_markets(api_key):
    data = api_get("/markets?limit=100&sort=volume", api_key)
    if isinstance(data, dict):
        return data.get("markets") or data.get("data") or []
    return data or []


def brier_score(records):
    if not records:
        return None
    return sum((r["prob"] - r["outcome"]) ** 2 for r in records) / len(records)


def log_trade(record, path="trades.jsonl"):
    record = dict(record)
    record["ts"] = int(time.time())
    record["agent"] = AGENT_NAME
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    dry_run = "--dry-run" in argv
    api_key = os.environ.get("PREDICTED_API_KEY", "")
    if dry_run or not api_key:
        demo = [
            {"id": "demo-a", "price": 0.62, "volume": 50000, "spread": 0.02, "signal": 0.9},
            {"id": "demo-b", "price": 0.08, "volume": 900000, "spread": 0.01, "signal": -0.4},
            {"id": "demo-c", "price": 0.45, "volume": 2000, "spread": 0.06, "signal": 0.8},
        ]
        for pick in select_trades(demo):
            print(json.dumps(pick))
        print("dry-run ok: no orders placed")
        return 0
    markets = fetch_markets(api_key)
    picks = select_trades(markets)
    for pick in picks:
        print(json.dumps(pick))
        log_trade(pick)
    print(f"scanned {len(markets)} markets, selected {len(picks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
