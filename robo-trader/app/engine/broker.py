"""
Corretora PAPER (simulada) — dinheiro 100% fictício, dentro do próprio app.

Se TRADING_MODE=testnet e as chaves da Binance Testnet estiverem configuradas,
cada entrada também envia uma ordem MARKET à testnet (dinheiro fictício da
testnet). Este broker NÃO possui — e nunca terá — qualquer função de saque,
transferência ou movimentação de dinheiro real.
"""
from typing import List, Optional

from . import execution


class PaperBroker:
    def __init__(self, cfg, store):
        self.cfg = cfg
        self.store = store
        self.equity = store.loaded_equity
        # listas canônicas — vivem no store (persistidas em data/state.json)
        self.positions: List[dict] = store.positions
        self.trades: List[dict] = store.trades
        self.testnet = None
        if (cfg.trading_mode or "paper").lower() == "testnet" and cfg.binance_testnet_key and cfg.binance_testnet_secret:
            try:
                from ..exchanges.binance_testnet import BinanceTestnetBroker
                self.testnet = BinanceTestnetBroker(cfg.binance_testnet_key, cfg.binance_testnet_secret)
                store.log_event("broker", "modo TESTNET: ordens enviadas à Binance Testnet (dinheiro fictício)")
            except Exception as e:
                store.log_event("broker", f"falha ao iniciar testnet ({e}) — seguindo em modo paper", "error")

    # ---------------- consultas ----------------

    def can_open(self, symbol: str) -> bool:
        return self.open_blocks(symbol) is None

    def open_blocks(self, symbol: str) -> Optional[str]:
        if any(p["symbol"] == symbol for p in self.positions):
            return "já existe posição aberta neste símbolo"
        if len(self.positions) >= self.cfg.max_open_trades:
            return f"limite de {self.cfg.max_open_trades} posições abertas atingido"
        return None

    def equity_value(self, last_closes: dict):
        unrealized = 0.0
        for p in self.positions:
            c = last_closes.get(p["symbol"])
            if c is None:
                continue
            if p["side"] == "long":
                unrealized += (c - p["entry"]) * p["qty"]
            else:
                unrealized += (p["entry"] - c) * p["qty"]
        return self.equity + unrealized, unrealized

    # ---------------- ações ----------------

    def open(self, sig: dict, symbol: str, candles: List[dict], i: int):
        pos = execution.open_position(sig, symbol, self.equity, self.cfg)
        if pos is None:
            return None
        pos["i_open"] = i
        pos["t_open"] = candles[i]["t"]
        if self.testnet is not None:
            try:
                side = "BUY" if sig["side"] == "long" else "SELL"
                self.testnet.market_order(symbol, side, round(pos["qty"], 6))
                pos["testnet_order"] = "ok"
            except Exception as e:
                pos["testnet_order"] = f"erro: {e}"
                self.store.log_event("testnet", f"falha na ordem testnet: {e}", "error")
        self.positions.append(pos)
        lado = "COMPRA" if sig["side"] == "long" else "VENDA"
        alvo = f" alvo={pos['target']:.4f}" if pos.get("target") else ""
        self.store.log_event(
            "trade",
            f"{lado} {symbol} qtd={pos['qty']:.6f} @ {pos['entry']:.4f} "
            f"[{sig.get('strategy_name', sig['strategy'])}] score={sig.get('score')} "
            f"stop={pos['stop']:.4f}{alvo}"
        )
        self.save()
        return pos

    def manage(self, symbol: str, candles: List[dict], j: int, ind):
        """Gerencia as posições abertas do símbolo na vela j. Fecha as que saíram."""
        closed = []
        for pos in [p for p in self.positions if p["symbol"] == symbol]:
            res = execution.manage_position(pos, candles, j, ind, self.cfg)
            if not res:
                continue
            price, reason = res
            pos["bars_held"] = j - pos["i_open"]
            trade = execution.settle(pos, price, reason, candles[j]["t"], self.cfg)
            self.equity += trade["pnl"]
            self.positions.remove(pos)
            self.trades.append(trade)
            if self.testnet is not None:
                try:
                    side = "SELL" if pos["side"] == "long" else "BUY"
                    self.testnet.market_order(symbol, side, round(pos["qty"], 6))
                except Exception as e:
                    self.store.log_event("testnet", f"falha ao zerar ordem testnet: {e}", "error")
            self.store.add_realized(trade["pnl"])
            sinal = "LUCRO" if trade["pnl"] >= 0 else "PREJUÍZO"
            self.store.log_event(
                "trade",
                f"FECHAMENTO {trade['symbol']} {sinal} {trade['pnl']:+.2f} USDT "
                f"({trade['pnl_pct']:+.2f}%) — {reason} [{trade.get('strategy_name')}]"
            )
            closed.append(trade)
        if closed:
            self.save()
        return closed

    def save(self):
        self.store.save_state(self.equity)