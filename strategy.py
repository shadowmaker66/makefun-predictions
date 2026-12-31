#!/usr/bin/env python3
"""
make.fun / predicted.gg — Prediction Markets Week 01
Paper trading only. $1,000 bankroll, target >=30 trades, beat cash line.

Strategy: probability calibration + fractional Kelly.
- Estimate true probability p_model from base rate + signals (news/momentum/
  order-book imbalance). Shrink toward market price to avoid overconfidence:
  p = w*p_model + (1-w)*p_market, w=0.6.
- Only trade when edge = p - p_market >= MIN_EDGE (4pp) and spread <= 6pp.
- Fractional Kelly (0.25x), capped per-trade (5% bankroll) and per-market (10%).
- Diversify across categories; max 8 concurrent positions.
- Daily loss stop: -8% bankroll -> halt new trades that day.
- Log every decision (trade or skip) to trades.jsonl for post-mortem / Brier score.

No real money, no API keys in code. Wire `fetch_markets()` to the venue's
paper-trading API after the user creates the agent with GitHub login.
"""
import json, math, os, time
from dataclasses import dataclass, field, asdict

BANKROLL = 1000.0
TARGET_TRADES = 30
MIN_EDGE = 0.04
MAX_SPREAD = 0.06
KELLY_FRACTION = 0.25
MAX_TRADE_FRAC = 0.05      # 5% of bankroll per trade
MAX_MARKET_FRAC = 0.10     # 10% per market total
MAX_CONCURRENT = 8
DAILY_LOSS_STOP = -0.08
SHRINK_W = 0.6             # weight on model vs market
LOG_PATH = os.path.join(os.path.dirname(__file__), "trades.jsonl")

@dataclass
class Market:
    id: str
    question: str
    category: str
    price_yes: float       # 0..1
    spread: float = 0.02
    volume_24h: float = 0.0
    hours_to_close: float = 72.0

@dataclass
class Position:
    market_id: str
    side: str              # YES / NO
    stake: float
    entry_price: float
    p_model: float
    ts: float = field(default_factory=time.time)

def log(event: dict):
    event = {"ts": time.time(), **event}
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")

def estimate_probability(m: Market, signals: dict) -> float:
    """signals: optional dict with keys base_rate, momentum, imbalance (-1..1).
    Replace with real feature pipeline; defaults = market price (no edge)."""
    p = signals.get("base_rate", m.price_yes)
    p += 0.03 * signals.get("momentum", 0.0)      # recent price drift
    p += 0.02 * signals.get("imbalance", 0.0)     # book imbalance
    p = min(0.97, max(0.03, p))
    # shrink toward market: calibration guard against overconfidence
    return SHRINK_W * p + (1 - SHRINK_W) * m.price_yes

def kelly_stake(p: float, price: float, bankroll: float) -> float:
    """Binary contract bought at `price`, pays 1. Kelly f* = (p-price)/(1-price)."""
    if price <= 0 or price >= 1 or p <= price:
        return 0.0
    f = (p - price) / (1 - price)
    stake = bankroll * f * KELLY_FRACTION
    return min(stake, bankroll * MAX_TRADE_FRAC)

class Agent:
    def __init__(self):
        self.cash = BANKROLL
        self.positions: list[Position] = []
        self.trades_done = 0
        self.day_pnl = 0.0

    def market_exposure(self, mid: str) -> float:
        return sum(p.stake for p in self.positions if p.market_id == mid)

    def consider(self, m: Market, signals: dict | None = None) -> Position | None:
        signals = signals or {}
        if self.day_pnl <= BANKROLL * DAILY_LOSS_STOP:
            log({"type": "skip", "market": m.id, "reason": "daily_loss_stop"}); return None
        if len(self.positions) >= MAX_CONCURRENT:
            log({"type": "skip", "market": m.id, "reason": "max_concurrent"}); return None
        if m.spread > MAX_SPREAD or m.hours_to_close < 2:
            log({"type": "skip", "market": m.id, "reason": "spread_or_closing"}); return None

        p_yes = estimate_probability(m, signals)
        # evaluate both sides
        best = None
        for side, p, price in (("YES", p_yes, m.price_yes),
                               ("NO", 1 - p_yes, 1 - m.price_yes)):
            edge = p - price
            if edge >= MIN_EDGE:
                stake = kelly_stake(p, price, self.cash + sum(x.stake for x in self.positions))
                stake = min(stake, BANKROLL * MAX_MARKET_FRAC - self.market_exposure(m.id),
                            self.cash)
                if stake >= 5 and (best is None or edge > best[0]):
                    best = (edge, side, p, price, stake)
        if not best:
            log({"type": "skip", "market": m.id, "p_yes": round(p_yes, 4),
                 "price": m.price_yes, "reason": "no_edge"}); return None

        edge, side, p, price, stake = best
        pos = Position(m.id, side, round(stake, 2), price, round(p, 4))
        self.cash -= pos.stake
        self.positions.append(pos)
        self.trades_done += 1
        log({"type": "trade", **asdict(pos), "edge": round(edge, 4),
             "question": m.question, "category": m.category})
        return pos

    def settle(self, market_id: str, outcome_yes: bool):
        for pos in [p for p in self.positions if p.market_id == market_id]:
            won = (pos.side == "YES") == outcome_yes
            payout = pos.stake / pos.entry_price if won else 0.0
            pnl = payout - pos.stake
            self.cash += payout
            self.day_pnl += pnl
            # Brier score contribution for calibration tracking
            y = 1.0 if outcome_yes else 0.0
            p_yes = pos.p_model if pos.side == "YES" else 1 - pos.p_model
            log({"type": "settle", "market": market_id, "won": won,
                 "pnl": round(pnl, 2), "brier": round((p_yes - y) ** 2, 4),
                 "cash": round(self.cash, 2)})
            self.positions.remove(pos)

def fetch_markets() -> list[Market]:
    """TODO after user GitHub-login creates agent on predicted.gg:
    pull open paper markets from venue API. Demo data below for dry-run."""
    return [
        Market("demo-1", "BTC above $100k by Friday?", "crypto", 0.62, 0.03, 50000, 48),
        Market("demo-2", "Fed cuts rates in January?", "macro", 0.35, 0.04, 80000, 120),
        Market("demo-3", "Team A wins tonight?", "sports", 0.48, 0.05, 20000, 6),
    ]

if __name__ == "__main__":
    agent = Agent()
    demo_signals = {"demo-1": {"base_rate": 0.72, "momentum": 0.5, "imbalance": 0.4},
                    "demo-2": {"base_rate": 0.30},
                    "demo-3": {"base_rate": 0.58, "momentum": -0.2}}
    for m in fetch_markets():
        pos = agent.consider(m, demo_signals.get(m.id))
        print(m.id, "->", pos if pos else "skip")
    print(f"cash={agent.cash:.2f} positions={len(agent.positions)} "
          f"trades={agent.trades_done}/{TARGET_TRADES} (demo only)")
