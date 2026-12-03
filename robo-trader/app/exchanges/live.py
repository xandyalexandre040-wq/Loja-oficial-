"""
Interface unificada de dados de mercado ao vivo (somente LEITURA de candles
públicos — nenhuma chave, nenhuma ordem, nenhum movimentação de dinheiro).

Exchanges suportadas (as 3 maiores do planeta por volume negociado):
- Binance (líder global, ~39% do spot em 2025)
- Bybit   (2ª, ~8%)
- OKX     (top-3 em derivados, ~7%)
"""


class ExchangeError(Exception):
    pass


SUPPORTED = ("binance", "bybit", "okx")


def make_data_client(exchange: str, symbol: str, timeframe: str):
    ex = (exchange or "binance").lower()
    if ex == "binance":
        from .binance import BinanceData
        return BinanceData(symbol, timeframe)
    if ex == "bybit":
        from .bybit import BybitData
        return BybitData(symbol, timeframe)
    if ex == "okx":
        from .okx import OkxData
        return OkxData(symbol, timeframe)
    raise ExchangeError(f"exchange não suportada: {exchange} (use: {', '.join(SUPPORTED)})")


class ExchangeFeed:
    """Feed de candles reais — mesma interface do DemoFeed."""

    def __init__(self, exchange: str, symbol: str, timeframe: str, limit: int = 500):
        self.client = make_data_client(exchange, symbol, timeframe)
        self.limit = limit
        self.symbol = symbol

    def get_candles(self, limit=None):
        return self.client.fetch_klines(limit or self.limit)

    def step(self):
        """No modo live não há 'step': os candles chegam sozinhos da exchange."""
        return None