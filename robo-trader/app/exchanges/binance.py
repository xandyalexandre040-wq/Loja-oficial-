"""
Binance — dados públicos de mercado (sem chave de API).
Maior exchange do planeta (~39% do volume spot global em 2025 — CoinGecko).
"""
import time

import httpx

from .live import ExchangeError

TF_SEC = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


class BinanceData:
    BASE = "https://api.binance.com"

    def __init__(self, symbol: str, timeframe: str = "15m"):
        self.symbol = symbol.upper()
        self.timeframe = timeframe if timeframe in TF_SEC else "15m"

    def fetch_klines(self, limit: int = 500):
        """Retorna velas FECHADAS no formato padrão {t,o,h,l,c,v} (t em ms)."""
        limit = max(60, min(int(limit), 1000))
        try:
            r = httpx.get(
                f"{self.BASE}/api/v3/klines",
                params={"symbol": self.symbol, "interval": self.timeframe, "limit": limit},
                timeout=12,
            )
            r.raise_for_status()
            rows = r.json()
        except Exception as e:
            raise ExchangeError(f"Binance: falha ao buscar candles ({e})")
        if not isinstance(rows, list):
            raise ExchangeError(f"Binance: resposta inesperada ({rows})")
        tf_ms = TF_SEC[self.timeframe] * 1000
        now_ms = time.time() * 1000
        out = []
        for k in rows:
            t = int(k[0])
            if t + tf_ms > now_ms:
                continue  # vela em formação — descartada
            out.append({
                "t": t,
                "o": float(k[1]), "h": float(k[2]), "l": float(k[3]),
                "c": float(k[4]), "v": float(k[5]),
            })
        return out