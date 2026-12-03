"""
Execução de posições — lógica ÚNICA usada pelo backtest E pelo robô ao vivo,
para que os resultados medidos sejam os mesmos que o robô opera.

Regras conservadoras (sem lookahead):
- Entrada no fechamento da vela de sinal (índice i).
- Saída verificada a partir da vela seguinte (i+1): stop PRIMEIRO (pior caso),
  depois alvo, depois regras da estratégia no fechamento, depois time stop.
- Fees e slippage aplicados em todas as pontas.
"""
from typing import List, Optional


def compute_qty(equity: float, entry: float, stop: float, cfg) -> float:
    """Sizing por risco fixo: arrisca risk_per_trade do patrimônio até o stop."""
    risk_amt = equity * cfg.risk_per_trade
    per_unit = entry - stop
    if per_unit <= 0:
        return 0.0
    qty = risk_amt / per_unit
    # sem alavancagem: nocional <= 95% do patrimônio
    max_qty = (equity * 0.95) / entry if entry > 0 else 0.0
    return min(qty, max_qty)


def open_position(sig: dict, symbol: str, equity: float, cfg) -> Optional[dict]:
    """Cria uma posição paper a partir de um sinal (preço já com slippage)."""
    side = sig["side"]
    raw_entry = sig["entry"]
    entry = raw_entry * (1 + cfg.slippage) if side == "long" else raw_entry * (1 - cfg.slippage)
    stop = sig["stop"]
    if side == "long" and stop >= entry:
        return None
    if side == "short" and stop <= entry:
        return None
    qty = compute_qty(equity, entry, stop, cfg)
    if qty <= 0:
        return None
    notional = qty * entry
    fee = notional * cfg.fee_rate
    return {
        "symbol": symbol,
        "strategy": sig["strategy"],
        "strategy_name": sig.get("strategy_name", sig["strategy"]),
        "side": side,
        "qty": qty,
        "entry": entry,
        "entry_raw": raw_entry,
        "stop0": stop,
        "stop": stop,
        "target": sig.get("target"),
        "be_at_r": bool((sig.get("exit_rule") or {}).get("be_at_r")),
        "be_done": False,
        "exit_rule": sig.get("exit_rule") or {"kind": "padrao", "time_stop": 96},
        "trail_hh": raw_entry,   # maior topo desde a entrada (trailing)
        "trail_ll": raw_entry,   # menor fundo desde a entrada
        "score": sig.get("score", 0),
        "pattern": sig.get("pattern"),
        "nome_pt": sig.get("nome_pt"),
        "reliability": sig.get("reliability"),
        "reason": sig.get("reason", ""),
        "notional": notional,
        "fee_entry": fee,
        "equity_at_open": equity,
        "risk_r": abs(entry - stop),
    }


def manage_position(pos: dict, candles: List[dict], j: int, ind, cfg):
    """
    Gerencia a posição na vela j (j > vela de entrada).
    Retorna (preço_saida, motivo) quando fecha, ou None.
    """
    c = candles[j]
    side = pos["side"]
    er = pos["exit_rule"] or {}
    exit_price = None
    reason = None

    if side == "long":
        pos["trail_hh"] = max(pos["trail_hh"], c["h"])
        # 1) breakeven ao atingir R de gatilho
        be_r = er.get("be_at_r")
        if be_r and not pos["be_done"] and pos["risk_r"] > 0:
            if c["h"] >= pos["entry"] + be_r * pos["risk_r"]:
                pos["stop"] = max(pos["stop"], pos["entry"])
                pos["be_done"] = True
        # 2) trailing (chandelier) para estratégia de tendência
        if er.get("kind") == "trail":
            a = (ind.atr[j] if ind.atr[j] else pos["entry"] * 0.01)
            pos["stop"] = max(pos["stop"], pos["trail_hh"] - er.get("atr_mult", 2.5) * a)
        # 3) saídas intrabar — stop primeiro (conservador)
        if c["l"] <= pos["stop"]:
            exit_price = c["o"] if c["o"] <= pos["stop"] else pos["stop"]
            reason = "stop" if not pos["be_done"] else ("breakeven" if abs(pos["stop"] - pos["entry"]) < 1e-9 else "trailing stop")
        elif pos["target"] and c["h"] >= pos["target"]:
            exit_price = c["o"] if c["o"] >= pos["target"] else pos["target"]
            reason = "alvo (take profit)"
    else:  # short
        pos["trail_ll"] = min(pos["trail_ll"], c["l"])
        be_r = er.get("be_at_r")
        if be_r and not pos["be_done"] and pos["risk_r"] > 0:
            if c["l"] <= pos["entry"] - be_r * pos["risk_r"]:
                pos["stop"] = min(pos["stop"], pos["entry"])
                pos["be_done"] = True
        if er.get("kind") == "trail":
            a = (ind.atr[j] if ind.atr[j] else pos["entry"] * 0.01)
            pos["stop"] = min(pos["stop"], pos["trail_ll"] + er.get("atr_mult", 2.5) * a)
        if c["h"] >= pos["stop"]:
            exit_price = c["o"] if c["o"] >= pos["stop"] else pos["stop"]
            reason = "stop"
        elif pos["target"] and c["l"] <= pos["target"]:
            exit_price = c["o"] if c["o"] <= pos["target"] else pos["target"]
            reason = "alvo (take profit)"

    # 4) regras específicas da estratégia, no fechamento
    if exit_price is None:
        kind = er.get("kind")
        if kind == "connors" and ind.rsi2[j] is not None and ind.rsi2[j] >= er.get("rsi2_exit", 65.0):
            exit_price = c["c"]
            reason = "RSI(2) normalizou (saída Connors)"
        elif kind == "connors" and er.get("sma5_exit") and ind.sma5[j] and c["c"] > ind.sma5[j] \
                and j - pos["i_open"] >= 2:
            exit_price = c["c"]
            reason = "fechamento acima da SMA5 (saída clássica Connors)"
        elif kind == "bollinger" and ind.bb_mid[j] and (
                (side == "long" and c["c"] >= ind.bb_mid[j]) or (side == "short" and c["c"] <= ind.bb_mid[j])):
            exit_price = c["c"]
            reason = "retorno à média das Bandas de Bollinger"

    # 5) time stop
    if exit_price is None:
        hold = er.get("time_stop", cfg.max_hold_bars)
        if j - pos["i_open"] >= hold:
            exit_price = c["c"]
            reason = f"time stop ({hold} velas)"

    if exit_price is None:
        return None
    return exit_price, reason


def settle(pos: dict, exit_price: float, reason: str, t_exit: int, cfg) -> dict:
    """Calcula P&L líquido (com fees de saída) e devolve o trade fechado."""
    side = pos["side"]
    if side == "long":
        gross = (exit_price - pos["entry"]) * pos["qty"]
    else:
        gross = (pos["entry"] - exit_price) * pos["qty"]
    fee_exit = exit_price * pos["qty"] * cfg.fee_rate
    fees = pos["fee_entry"] + fee_exit
    pnl = gross - fees
    cost = pos["notional"]
    trade = {
        "symbol": pos["symbol"],
        "strategy": pos["strategy"],
        "strategy_name": pos.get("strategy_name"),
        "side": side,
        "qty": pos["qty"],
        "entry": pos["entry"],
        "exit": exit_price,
        "stop0": pos["stop0"],
        "target": pos.get("target"),
        "pnl": round(pnl, 8),
        "pnl_pct": round(pnl / cost * 100.0, 4) if cost else 0.0,
        "fees": round(fees, 8),
        "reason": reason,
        "score": pos.get("score"),
        "pattern": pos.get("pattern"),
        "nome_pt": pos.get("nome_pt"),
        "reliability": pos.get("reliability"),
        "t_open": pos.get("t_open"),
        "t_close": t_exit,
        "bars_held": pos.get("bars_held"),
        "open_reason": pos.get("reason", ""),
    }
    return trade