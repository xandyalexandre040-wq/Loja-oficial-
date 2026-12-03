"""
API REST gerada pelo app — "a API" que controla o robô.

O que esta API FAZ: authorize dono (PIN), ligar/desligar robô, kill switch,
consultar mercado/sinais/trades/patrimônio, rodar backtest e ajustar risco.
O que esta API NÃO FAZ (nunca fará): sacar, transferir ou movimentar dinheiro.
Não existe endpoint de saque/transferência neste código — por design.
"""
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..engine import backtest
from ..engine.patterns import RELIABILITY, RELIABILITY_SOURCE
from ..engine.strategies import STRATEGIES

router = APIRouter(prefix="/api")

VALID_TF = {"1m", "5m", "15m", "1h", "4h", "1d"}


class AuthorizeIn(BaseModel):
    pin: str


class RobotIn(BaseModel):
    token: str = ""
    auto_trade: bool = False


class BacktestIn(BaseModel):
    symbol: str = ""
    timeframe: str = ""
    split: float = 0.2


class ConfigIn(BaseModel):
    token: str = ""
    risk_per_trade: Optional[float] = None
    min_confluence_score: Optional[float] = None
    take_profit_r: Optional[float] = None
    max_open_trades: Optional[int] = None
    symbol: Optional[str] = None
    timeframe: Optional[str] = None


# ---------------- helpers ----------------

def _state(request: Request):
    st = request.app.state
    return st.cfg, st.store, st.robot, st.auth


def _require_token(store, auth, token: str):
    if not auth.valid(token):
        raise HTTPException(
            status_code=401,
            detail="Token de autorização inválido ou expirado. O dono da conta deve autorizar com o PIN.",
        )


def _get_candles(cfg, robot, symbol: str, timeframe: str, limit: int):
    feed = robot.feeds.get(symbol)
    if feed is not None and getattr(feed, "timeframe", timeframe) == timeframe:
        if cfg.data_mode == "demo":
            return feed.history(limit)
        return feed.get_candles(limit)
    if cfg.data_mode == "demo":
        from ..exchanges.demo import DemoFeed
        return DemoFeed(symbol, timeframe, seed=cfg.demo_seed, history=max(limit, 600)).history(limit)
    from ..exchanges.live import ExchangeFeed
    return ExchangeFeed(cfg.exchange, symbol, timeframe, limit).get_candles(limit)


def _public_status(cfg, store, robot):
    closes = {sym: cl[-1]["c"] for sym, cl in robot.last_candles.items() if cl}
    total, unreal = robot.broker.equity_value(closes)
    n = len(store.trades)
    wins = sum(1 for t in store.trades if t["pnl"] > 0)
    return {
        "app": "Robô Trader",
        "version": "1.0.0",
        "data_mode": cfg.data_mode,
        "exchange": cfg.exchange,
        "trading_mode": cfg.trading_mode,
        "symbols": cfg.symbol_list,
        "timeframe": cfg.timeframe,
        "robot_running": robot.running,
        "auto_trade": store.auto_trade,
        "killed": store.killed,
        "kill_reason": store.kill_reason,
        "bars_processed": robot.bars_processed,
        "equity": round(total, 2),
        "unrealized": round(unreal, 2),
        "daily_pnl": round(store.daily_realized, 2),
        "daily_loss_limit": round(cfg.daily_loss_limit * store.day_start_equity, 2),
        "open_positions": len(store.positions),
        "trades_total": n,
        "win_rate": round(wins / n * 100, 1) if n else None,
        "last_error": robot.last_error,
        "server_time": int(time.time()),
    }


# ---------------- endpoints públicos (leitura) ----------------

@router.get("/health")
def health():
    return {"ok": True, "time": int(time.time())}


@router.get("/status")
def status(request: Request):
    cfg, store, robot, _ = _state(request)
    return _public_status(cfg, store, robot)


@router.get("/market/candles")
def market_candles(request: Request, symbol: str = "", timeframe: str = "", limit: int = 400):
    cfg, store, robot, _ = _state(request)
    symbol = (symbol or cfg.symbol_list[0]).upper()
    timeframe = timeframe or cfg.timeframe
    if timeframe not in VALID_TF:
        raise HTTPException(400, f"timeframe inválido. Use: {sorted(VALID_TF)}")
    limit = max(100, min(int(limit), 3000))
    try:
        candles = _get_candles(cfg, robot, symbol, timeframe, limit)
    except Exception as e:
        raise HTTPException(502, f"falha ao buscar candles: {e}")
    return {"symbol": symbol, "timeframe": timeframe, "source": cfg.data_mode, "candles": candles}


@router.get("/signals")
def signals(request: Request, limit: int = 60):
    _, store, _, _ = _state(request)
    return {"signals": list(store.signals)[: max(1, min(limit, 500))]}


@router.get("/positions")
def positions(request: Request):
    _, store, robot, _ = _state(request)
    closes = {sym: cl[-1]["c"] for sym, cl in robot.last_candles.items() if cl}
    out = []
    for p in store.positions:
        cur = closes.get(p["symbol"])
        upnl = None
        upnl_pct = None
        if cur:
            upnl = (cur - p["entry"]) * p["qty"] if p["side"] == "long" else (p["entry"] - cur) * p["qty"]
            upnl_pct = upnl / (p["qty"] * p["entry"]) * 100 if p["entry"] else None
        out.append({**{k: p.get(k) for k in (
            "symbol", "side", "qty", "entry", "stop", "target", "strategy", "strategy_name",
            "score", "pattern", "nome_pt", "reliability", "reason", "t_open", "testnet_order")},
            "current_price": cur,
            "unrealized_pnl": round(upnl, 2) if upnl is not None else None,
            "unrealized_pnl_pct": round(upnl_pct, 2) if upnl_pct is not None else None})
    return {"positions": out}


@router.get("/trades")
def trades(request: Request, limit: int = 100):
    _, store, _, _ = _state(request)
    limit = max(1, min(int(limit), 2000))
    return {"trades": list(reversed(store.trades[-limit:])), "total": len(store.trades)}


@router.get("/equity")
def equity(request: Request):
    _, store, _, _ = _state(request)
    return {"curve": store.equity_curve[-1500:]}


@router.get("/events")
def events(request: Request, limit: int = 80):
    _, store, _, _ = _state(request)
    return {"events": list(store.events)[: max(1, min(limit, 300))]}


@router.get("/strategies")
def strategies_info():
    return {
        "strategies": STRATEGIES,
        "pattern_reliability": RELIABILITY,
        "reliability_source": RELIABILITY_SOURCE,
        "aviso": (
            "Nenhuma estratégia garante 80% de acerto — isso não existe de forma sustentável. "
            "Os números acima são taxas de REVERSÃO histórica de padrões (Bulkowski/estudos 2024–2026). "
            "Use a aba Backtest para medir a assertividade real no ativo e período escolhidos."
        ),
    }


@router.get("/config")
def get_config(request: Request):
    cfg, store, _, _ = _state(request)
    return {
        "data_mode": cfg.data_mode,
        "exchange": cfg.exchange,
        "trading_mode": cfg.trading_mode,
        "symbols": cfg.symbol_list,
        "timeframe": cfg.timeframe,
        "risk_per_trade": cfg.risk_per_trade,
        "min_confluence_score": cfg.min_confluence_score,
        "take_profit_r": cfg.take_profit_r,
        "max_open_trades": cfg.max_open_trades,
        "daily_loss_limit": cfg.daily_loss_limit,
        "fee_rate": cfg.fee_rate,
        "slippage": cfg.slippage,
        "allow_short": cfg.allow_short,
        "min_pattern_reliability": cfg.min_pattern_reliability,
        "demo_candle_sec": cfg.demo_candle_sec,
        "poll_sec": cfg.poll_sec,
        "starting_equity": cfg.starting_equity,
    }


# ---------------- endpoints do dono (autorização via PIN) ----------------

@router.post("/auth/authorize")
def authorize(request: Request, body: AuthorizeIn):
    _, store, _, auth = _state(request)
    ok, token, err = auth.authorize(body.pin)
    if not ok:
        store.log_event("auth", "tentativa de autorização com PIN incorreto", "error")
        raise HTTPException(401, err)
    store.log_event("auth", "dono autorizou o acesso (token emitido)")
    return {"token": token, "expires_in_sec": auth.expires_in()}


@router.post("/robot/start")
async def robot_start(request: Request, body: RobotIn):
    cfg, store, robot, auth = _state(request)
    _require_token(store, auth, body.token)
    if body.auto_trade and cfg.data_mode == "live":
        store.log_event(
            "aviso",
            "auto-trade com DADOS REAIS da exchange — as ordens continuam em modo "
            f"'{cfg.trading_mode}' (paper/testnet). Dinheiro real nunca é movimentado pelo app."
        )
    result = await robot.start(auto_trade=body.auto_trade)
    return {**result, "status": _public_status(cfg, store, robot)}


@router.post("/robot/stop")
async def robot_stop(request: Request, body: RobotIn):
    _, store, robot, auth = _state(request)
    _require_token(store, auth, body.token)
    await robot.stop()
    return {"ok": True}


@router.post("/robot/kill")
async def robot_kill(request: Request):
    """Kill switch de emergência — pode ser acionado SEM token (ação protetiva)."""
    _, store, robot, _ = _state(request)
    robot.kill()
    await robot.stop()
    return {"ok": True, "killed": True}


@router.post("/backtest")
def run_backtest(request: Request, body: BacktestIn):
    cfg, store, robot, _ = _state(request)
    symbol = (body.symbol or cfg.symbol_list[0]).upper()
    timeframe = body.timeframe or cfg.timeframe
    if timeframe not in VALID_TF:
        raise HTTPException(400, "timeframe inválido")
    split = max(0.0, min(float(body.split), 0.5))
    cache_key = (symbol, timeframe, split, cfg.data_mode, cfg.min_confluence_score,
                 cfg.take_profit_r, cfg.risk_per_trade)
    cached = getattr(request.app.state, "bt_cache", {}).get(cache_key)
    if cached and time.time() - cached[0] < 300:
        return cached[1]
    limit = 3000 if cfg.data_mode == "demo" else 1000
    try:
        candles = _get_candles(cfg, robot, symbol, timeframe, limit)
    except Exception as e:
        raise HTTPException(502, f"falha ao buscar dados para backtest: {e}")
    results = backtest.run_all(candles, cfg, cfg.starting_equity, split=split)
    payload = {
        "symbol": symbol,
        "timeframe": timeframe,
        "candles": len(candles),
        "split_out_of_sample": split,
        "costs": {"fee_rate": cfg.fee_rate, "slippage": cfg.slippage},
        "results": results,
        "aviso": ("Assertividade medida com fees+slippage e sem lookahead. A coluna "
                  "'out-of-sample' é a janela final que o robô nunca usaria na decisão — "
                  "o número mais honesto. Resultado passado não garante resultado futuro."),
        "generated_at": int(time.time()),
    }
    if not hasattr(request.app.state, "bt_cache"):
        request.app.state.bt_cache = {}
    request.app.state.bt_cache[cache_key] = (time.time(), payload)
    return payload


@router.post("/config")
def update_config(request: Request, body: ConfigIn):
    cfg, store, robot, auth = _state(request)
    _require_token(store, auth, body.token)
    changed = []
    if body.risk_per_trade is not None:
        if not (0.001 <= body.risk_per_trade <= 0.05):
            raise HTTPException(400, "risk_per_trade deve estar entre 0,1% e 5%")
        cfg.risk_per_trade = body.risk_per_trade
        changed.append(f"risco por trade: {body.risk_per_trade:.1%}")
    if body.min_confluence_score is not None:
        if not (0.5 <= body.min_confluence_score <= 5):
            raise HTTPException(400, "min_confluence_score deve estar entre 0,5 e 5")
        cfg.min_confluence_score = body.min_confluence_score
        changed.append(f"score mínimo: {body.min_confluence_score}")
    if body.take_profit_r is not None:
        if not (0.5 <= body.take_profit_r <= 10):
            raise HTTPException(400, "take_profit_r deve estar entre 0,5 e 10")
        cfg.take_profit_r = body.take_profit_r
        changed.append(f"alvo: {body.take_profit_r}R")
    if body.max_open_trades is not None:
        if not (1 <= body.max_open_trades <= 10):
            raise HTTPException(400, "max_open_trades deve estar entre 1 e 10")
        cfg.max_open_trades = body.max_open_trades
        changed.append(f"máx. posições: {body.max_open_trades}")
    if body.timeframe is not None:
        if body.timeframe not in VALID_TF:
            raise HTTPException(400, "timeframe inválido")
        if body.timeframe != cfg.timeframe:
            cfg.timeframe = body.timeframe
            robot.reload_feeds()
            changed.append(f"timeframe: {body.timeframe}")
    if body.symbol is not None:
        sym = body.symbol.strip().upper()
        if not sym:
            raise HTTPException(400, "símbolo vazio")
        if sym != ",".join(cfg.symbol_list):
            cfg.symbols = sym
            robot.reload_feeds()
            changed.append(f"símbolo: {sym}")
    if changed:
        store.log_event("config", "configuração alterada pelo dono: " + "; ".join(changed))
    return {"ok": True, "changed": changed, "config": get_config(request)}