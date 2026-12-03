"""
Configurações do Robô Trader.

Tudo é controlado por variáveis de ambiente (ver .env.example).
PADRÃO DE SEGURANÇA: modo demo + negociação paper (dinheiro 100% fictício).
O app NÃO possui nenhum endpoint de saque/transferência de dinheiro.
"""
import os
from dataclasses import dataclass


def _s(k: str, d: str) -> str:
    return os.environ.get(k, d)


def _f(k: str, d: str) -> float:
    try:
        return float(os.environ.get(k, d))
    except ValueError:
        return float(d)


def _i(k: str, d: str) -> int:
    try:
        return int(os.environ.get(k, d))
    except ValueError:
        return int(d)


def _b(k: str, d: str) -> bool:
    return os.environ.get(k, d).strip().lower() in ("1", "true", "yes", "on", "sim")


@dataclass
class Settings:
    # ---- Servidor ----
    host: str = _s("HOST", "0.0.0.0")
    port: int = _i("PORT", "8000")

    # ---- Dados de mercado ----
    # DATA_MODE=demo  -> gerador de mercado simulado (funciona offline, padrão)
    # DATA_MODE=live  -> candles reais das exchanges (Binance/Bybit/OKX, API pública, sem chave)
    data_mode: str = _s("DATA_MODE", "demo")
    exchange: str = _s("EXCHANGE", "binance").lower()  # binance | bybit | okx
    symbols: str = _s("SYMBOLS", "BTCUSDT")            # separados por vírgula
    timeframe: str = _s("TIMEFRAME", "15m")            # 1m 5m 15m 1h 4h 1d
    candle_limit: int = _i("CANDLE_LIMIT", "500")
    poll_sec: int = _i("POLL_SEC", "30")               # intervalo no modo live
    demo_candle_sec: int = _i("DEMO_CANDLE_SEC", "8")  # velocidade de uma vela no modo demo
    demo_seed: str = _s("DEMO_SEED", "demo-2026")

    # ---- Negociação ----
    # TRADING_MODE=paper   -> corretora simulada dentro do app (padrão, dinheiro fictício)
    # TRADING_MODE=testnet -> ordens reais na Binance TESTNET (dinheiro fictício da testnet)
    trading_mode: str = _s("TRADING_MODE", "paper")
    binance_testnet_key: str = _s("BINANCE_TESTNET_KEY", "")
    binance_testnet_secret: str = _s("BINANCE_TESTNET_SECRET", "")

    # ---- Dono da conta / autorização ----
    owner_pin: str = _s("OWNER_PIN", "2468")
    token_hours: int = _i("TOKEN_HOURS", "12")

    # ---- Risco e execução ----
    starting_equity: float = _f("STARTING_EQUITY", "10000")
    risk_per_trade: float = _f("RISK_PER_TRADE", "0.01")       # 1% do patrimônio por trade
    max_open_trades: int = _i("MAX_OPEN_TRADES", "3")
    daily_loss_limit: float = _f("DAILY_LOSS_LIMIT", "0.05")   # mata o robô se perder 5% no dia
    take_profit_r: float = _f("TAKE_PROFIT_R", "2.0")          # alvo em múltiplos de R
    min_confluence_score: float = _f("MIN_CONFLUENCE_SCORE", "2.5")
    min_pattern_reliability: float = _f("MIN_PATTERN_RELIABILITY", "0.55")
    allow_short: bool = _b("ALLOW_SHORT", "false")             # spot: só compra por padrão
    fee_rate: float = _f("FEE_RATE", "0.001")                  # 0,1% por lado (taker típico)
    slippage: float = _f("SLIPPAGE", "0.0005")                 # 0,05% de deslizamento
    max_hold_bars: int = _i("MAX_HOLD_BARS", "96")

    # ---- Infra ----
    auto_start: bool = _b("AUTO_START", "false")  # inicia analisando (SEM negociar) no boot
    data_dir: str = _s("DATA_DIR", "data")

    @property
    def symbol_list(self):
        return [s.strip().upper() for s in self.symbols.split(",") if s.strip()]


SETTINGS = Settings()