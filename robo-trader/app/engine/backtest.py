"""
Backtester das estratégias de padrões gráficos.

Métricas honestas: win rate (assertividade), profit factor, expectancy,
drawdown máximo e retorno total — SEMPRE com fees + slippage e SEM lookahead
(entrada no fechamento da vela de sinal, saídas a partir da vela seguinte).
Suporta divisão in-sample/out-of-sample para evidenciar overfitting.
"""
import math
from typing import List, Optional

from . import execution
from .indicators import Indicators
from .strategies import EVALUATORS, STRATEGIES, evaluate_all


def _metrics(trades: List[dict], equity_final: float, start_equity: float, curve: List[float]) -> dict:
    n = len(trades)
    if n == 0:
        return {
            "trades": 0, "win_rate": None, "avg_win_pct": None, "avg_loss_pct": None,
            "profit_factor": None, "expectancy_pct": None, "max_drawdown_pct": None,
            "total_return_pct": round((equity_final / start_equity - 1) * 100, 2),
            "sharpe_por_trade": None, "scratches": 0,
        }
    # Saídas em "breakeven" (stop movido ao preço de entrada após +1R) são
    # neutras: nem acerto nem erro — contam à parte, como praxe em backtests.
    scratches = [t for t in trades if t.get("reason") == "breakeven"]
    decisive = [t for t in trades if t.get("reason") != "breakeven"]
    nd = len(decisive)
    wins = [t for t in decisive if t["pnl"] > 0]
    losses = [t for t in decisive if t["pnl"] <= 0]
    win_rate = (len(wins) / nd) if nd else 0.0
    sum_win = sum(t["pnl"] for t in wins)
    sum_loss = abs(sum(t["pnl"] for t in losses))
    pf = (sum_win / sum_loss) if sum_loss > 0 else None
    exp = sum(t["pnl_pct"] for t in trades) / n
    peak = -math.inf
    max_dd = 0.0
    for e in curve:
        peak = max(peak, e)
        if peak > 0:
            max_dd = max(max_dd, (peak - e) / peak * 100)
    rets = [t["pnl_pct"] for t in trades]
    mean = exp
    var = sum((r - mean) ** 2 for r in rets) / n if n > 1 else 0.0
    std = math.sqrt(var)
    sharpe = (mean / std) if std > 0 else None
    return {
        "trades": n,
        "win_rate": round(win_rate * 100, 1),
        "avg_win_pct": round(sum(t["pnl_pct"] for t in wins) / len(wins), 3) if wins else None,
        "avg_loss_pct": round(sum(t["pnl_pct"] for t in losses) / len(losses), 3) if losses else None,
        "profit_factor": round(pf, 2) if pf is not None else None,
        "expectancy_pct": round(exp, 3),
        "max_drawdown_pct": round(max_dd, 2),
        "total_return_pct": round((equity_final / start_equity - 1) * 100, 2),
        "sharpe_por_trade": round(sharpe, 2) if sharpe is not None else None,
        "scratches": len(scratches),
        "nota_win_rate": "acertos / trades decididos (saídas em breakeven contam à parte)",
    }


def run(candles: List[dict], ind: Indicators, strategy_id: Optional[str], cfg,
        start_equity: float, split: float = 0.0) -> dict:
    """
    Roda o backtest. strategy_id=None -> ensemble (voto do robô: melhor sinal
    com score >= mínimo entre todas as estratégias habilitadas).
    split: fração final reservada para out-of-sample (ex.: 0.2 = 20%).
    """
    warm = max(ind.WARMUP, 60)
    n = len(candles)
    if n <= warm + 30:
        return {"error": f"dados insuficientes ({n} velas, mínimo ~{warm + 30})", "strategy": strategy_id}

    oos_start = int(n * (1.0 - split)) if split and split > 0 else n
    equity = start_equity
    trades: List[dict] = []
    oos_trades: List[dict] = []
    curve = [equity]
    pos = None

    for i in range(warm, n - 1):
        c = candles[i]
        # 1) gerenciar posição aberta nesta vela
        if pos is not None:
            res = execution.manage_position(pos, candles, i, ind, cfg)
            if res:
                exit_price, reason = res
                pos["bars_held"] = i - pos["i_open"]
                trade = execution.settle(pos, exit_price, reason, c["t"], cfg)
                equity += trade["pnl"]
                trades.append(trade)
                if i >= oos_start:
                    oos_trades.append(trade)
                curve.append(equity)
                pos = None
        # 2) procurar nova entrada no fechamento desta vela
        if pos is None:
            if strategy_id is None:
                from .strategies import pick_ensemble_signal
                sig = pick_ensemble_signal(ind, i, cfg)
            else:
                fn = EVALUATORS.get(strategy_id)
                sig = fn(ind, i, cfg) if fn else None
                if sig and sig["score"] < cfg.min_confluence_score:
                    sig = None
            if sig and not (sig["side"] == "short" and not cfg.allow_short):
                p = execution.open_position(sig, "SYMBOL", equity, cfg)
                if p:
                    p["i_open"] = i
                    p["t_open"] = c["t"]
                    pos = p

    # fecha posição remanescente no último preço
    if pos is not None:
        last = candles[-1]
        pos["bars_held"] = (n - 1) - pos["i_open"]
        trade = execution.settle(pos, last["c"], "fim dos dados", last["t"], cfg)
        equity += trade["pnl"]
        trades.append(trade)
        curve.append(equity)

    out = _metrics(trades, equity, start_equity, curve)
    out["strategy"] = strategy_id or "ensemble_robo"
    if split and split > 0:
        oos = _metrics(oos_trades, start_equity * (1 + sum(t["pnl_pct"] for t in oos_trades) / 100.0),
                       start_equity, [start_equity])
        out["out_of_sample"] = {
            "trades": oos["trades"],
            "win_rate": oos["win_rate"],
            "expectancy_pct": oos["expectancy_pct"],
            "total_return_pct": oos["total_return_pct"],
            "nota": "janela final nunca vista na decisão de entradas — o número mais honesto",
        }
    return out


def run_all(candles: List[dict], cfg, start_equity: float, split: float = 0.0) -> List[dict]:
    """Backtest de todas as estratégias + ensemble do robô."""
    ind = Indicators(candles)
    results = []
    for meta in STRATEGIES:
        r = run(candles, ind, meta["id"], cfg, start_equity, split=split)
        r["nome"] = meta["nome"]
        r["tipo"] = meta["tipo"]
        r["fonte"] = meta["fonte"]
        results.append(r)
    r = run(candles, ind, None, cfg, start_equity, split=split)
    r["nome"] = "ROBÔ (ensemble com voto de confluência)"
    r["tipo"] = "todas as estratégias + gestão de risco"
    r["fonte"] = "combinação das 5 estratégias acima com filtros de risco"
    results.append(r)
    return results