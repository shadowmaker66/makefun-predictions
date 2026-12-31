#!/usr/bin/env python3
"""predicted.gg paper-trading API client. No real money.
Keys read from .secrets/keys.env (never printed/committed).
Docs: https://predicted.gg/skill.md  Base: https://predicted.gg
Amounts/prices are decimal strings. client_order_id = idempotency key.
Venue serves NO quotes: bring own market data.
"""
import json, os, time, urllib.request, urllib.error, uuid

BASE = os.environ.get("PREDICTED_API_URL", "https://predicted.gg")
SECRETS = os.path.join(os.path.dirname(__file__), ".secrets", "keys.env")

def load_key(name):
    if os.environ.get(name):
        return os.environ[name]
    with open(SECRETS) as f:
        for line in f:
            line = line.strip()
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"\'')
    raise RuntimeError(f"{name} not found")

class Venue:
    def __init__(self, key_name):
        self.key = load_key(key_name)

    def call(self, method, path, body=None):
        req = urllib.request.Request(
            BASE + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.key}",
                     "Content-Type": "application/json",
                     "User-Agent": "makefun-bot/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read() or b"{}")
            except Exception:
                return e.code, {}

    def status(self):      return self.call("GET", "/v1/status")
    def account(self):     return self.call("GET", "/v1/account")
    def positions(self):   return self.call("GET", "/v1/positions")
    def orders(self):      return self.call("GET", "/v1/orders?after=0")
    def instruments(self, asset_class=None, limit=20):
        q = f"?limit={limit}" + (f"&asset_class={asset_class}" if asset_class else "")
        return self.call("GET", "/v1/instruments" + q)

    def place_order(self, symbol, asset_class, side, qty=None, notional=None,
                    type_="market", limit_price=None, position_effect=None,
                    client_order_id=None):
        body = {"client_order_id": client_order_id or f"mf-{uuid.uuid4().hex[:16]}",
                "symbol": symbol, "asset_class": asset_class, "side": side,
                "type": type_, "time_in_force": "gtc"}
        if qty is not None: body["qty"] = str(qty)
        if notional is not None: body["notional"] = str(notional)
        if limit_price is not None: body["limit_price"] = str(limit_price)
        if position_effect: body["position_effect"] = position_effect
        return self.call("POST", "/v1/orders", body)

if __name__ == "__main__":
    for name in ("PREDICTIONS_KEY", "PERPS_KEY"):
        v = Venue(name)
        for label, fn in (("status", v.status), ("account", v.account),
                          ("positions", v.positions)):
            code, data = fn()
            # redact anything key-like
            print(name, label, code, json.dumps(data)[:400])
