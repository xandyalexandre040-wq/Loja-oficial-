"""
OKX — dados públicos de mercado (sem chave de API).
Top-3 mundial em derivados e uma das maiores em spot (~7% — CoinGecko 2025).
"""
import time

import httpx

from .live import ExchangeError

BAR = {"1m": "1m", "5m": "5m", "15m": "15m", "1h": "1H", "4h": "4H", "1d": "1D"}
TF_SEC = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


class OkxData:
    BASE = "https://www.okx.com"

    def __init__(self, symbol: str, timeframe: str = "15m"):
        self.symbol = symbol.upper()
        self.timeframe = timeframe if timeframe in BAR else "15m"

    def _inst_id(self) -> str:
        s = self.symbol
        for quote in ("USDT", "USDC", "BTC"):
            if s.endswith(quote):
                return f"{s[:-len(quote)]}-{quote}"
        return s

    def fetch_klines(self, limit: int = 500):
        limit = max(60, min(int(limit), 300))  # OKX limita a 300 por chamada
        try:
            r = httpx.get(
                f"{self.BASE}/api/v5/market/candles",
                params={"instId": self._inst_id(), "bar": BAR[self.timeframe], "limit": limit},
                timeout=12,
            )
            r.raise_for_status()
            payload = r.json()
        except Exception as e:
            raise ExchangeError(f"OKX: falha ao buscar candles ({e})")
        if payload.get("code") != "0":
            raise ExchangeError(f"OKX: {payload.get('msg')}")
        rows = payload["data"]  # mais recente primeiro: [ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm]
        tf_ms = TF_SEC[self.timeframe] * 1000
        now_ms = time.time() * 1000
        out = []
        for k in rows:
            t = int(k[0])
            confirmed = len(k) < 9 or str(k[8]) == "1"
            if not confirmed or t + tf_ms > now_ms:
                continue  # vela em formação / não confirmada
            out.append({
                "t": t,
                "o": float(k[1]), "h": float(k[2]), "l": float(k[3]),
                "c": float(k[4]), "v": float(k[5]),
            })
        out.reverse()
        return out