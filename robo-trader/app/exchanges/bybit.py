"""
Bybit — dados públicos de mercado (sem chave de API).
2ª maior exchange do planeta por volume (~8% do spot global em 2025 — CoinGecko).
"""
import time

import httpx

from .live import ExchangeError

INTERVAL = {"1m": "1", "5m": "5", "15m": "15", "1h": "60", "4h": "240", "1d": "D"}
TF_SEC = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


class BybitData:
    BASE = "https://api.bybit.com"

    def __init__(self, symbol: str, timeframe: str = "15m"):
        self.symbol = symbol.upper()
        self.timeframe = timeframe if timeframe in INTERVAL else "15m"

    def fetch_klines(self, limit: int = 500):
        limit = max(60, min(int(limit), 1000))
        try:
            r = httpx.get(
                f"{self.BASE}/v5/market/kline",
                params={
                    "category": "spot",
                    "symbol": self.symbol,
                    "interval": INTERVAL[self.timeframe],
                    "limit": limit,
                },
                timeout=12,
            )
            r.raise_for_status()
            payload = r.json()
        except Exception as e:
            raise ExchangeError(f"Bybit: falha ao buscar candles ({e})")
        if payload.get("retCode") != 0:
            raise ExchangeError(f"Bybit: {payload.get('retMsg')}")
        rows = payload["result"]["list"]  # mais recente primeiro: [start, o, h, l, c, v, turnover]
        tf_ms = TF_SEC[self.timeframe] * 1000
        now_ms = time.time() * 1000
        out = []
        for k in rows:
            t = int(k[0])
            if t + tf_ms > now_ms:
                continue  # vela em formação
            out.append({
                "t": t,
                "o": float(k[1]), "h": float(k[2]), "l": float(k[3]),
                "c": float(k[4]), "v": float(k[5]),
            })
        out.reverse()
        return out