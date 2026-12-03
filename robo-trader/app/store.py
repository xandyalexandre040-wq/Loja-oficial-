"""
Estado compartilhado do app (sinais, trades, patrimônio, eventos, limites diários)
com persistência simples em JSON (data/state.json).
"""
import collections
import json
import time
from datetime import date, datetime, timezone
from pathlib import Path


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, cfg):
        self.cfg = cfg
        self.auth = None  # AuthManager (injetado no boot)
        # estado do robô
        self.robot_running = False
        self.auto_trade = False
        self.killed = False
        self.kill_reason = None
        # dados
        self.signals = collections.deque(maxlen=500)
        self.trades = []          # lista canônica (compartilhada com a corretora)
        self.positions = []       # lista canônica (compartilhada com a corretora)
        self.equity_curve = []    # [{t, equity, unrealized}]
        self.events = collections.deque(maxlen=300)
        # controle diário
        self.day = date.today().isoformat()
        self.day_start_equity = float(cfg.starting_equity)
        self.daily_realized = 0.0
        self._sig_seq = 0
        self.data_dir = Path(cfg.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.load_state()

    # ---------------- eventos ----------------

    def log_event(self, kind: str, msg: str, level: str = "info"):
        self.events.appendleft({"ts": _now_iso(), "kind": kind, "msg": msg, "level": level})

    # ---------------- sinais ----------------

    def add_signal(self, symbol: str, timeframe: str, sig: dict, action: str, decision: str) -> dict:
        self._sig_seq += 1
        rec = {
            "id": self._sig_seq,
            "ts": _now_iso(),
            "t": int(sig.get("t", time.time() * 1000)),
            "symbol": symbol,
            "timeframe": timeframe,
            "strategy": sig.get("strategy"),
            "strategy_name": sig.get("strategy_name"),
            "side": sig.get("side"),
            "pattern": sig.get("pattern"),
            "nome_pt": sig.get("nome_pt"),
            "reliability": sig.get("reliability"),
            "score": sig.get("score"),
            "entry": sig.get("entry"),
            "stop": sig.get("stop"),
            "target": sig.get("target"),
            "reason": sig.get("reason"),
            "action": action,
            "decision": decision,
        }
        self.signals.appendleft(rec)
        return rec

    # ---------------- patrimônio / dia ----------------

    def roll_day(self, equity: float):
        today = date.today().isoformat()
        if today != self.day:
            self.day = today
            self.day_start_equity = equity
            self.daily_realized = 0.0
            self.log_event("dia", f"novo dia — limite de perda diária recalculado a partir de {equity:.2f}")

    def add_realized(self, pnl: float):
        self.daily_realized += pnl

    def push_equity(self, t: int, equity: float, unrealized: float = 0.0):
        self.equity_curve.append({"t": int(t), "equity": round(equity, 2), "unrealized": round(unrealized, 2)})
        if len(self.equity_curve) > 4000:
            self.equity_curve = self.equity_curve[-4000:]

    # ---------------- persistência ----------------

    @property
    def state_path(self):
        return self.data_dir / "state.json"

    def save_state(self, equity: float):
        try:
            payload = {
                "equity": equity,
                "positions": self.positions[-50:],
                "trades": self.trades[-2000:],
                "curve": self.equity_curve[-2000:],
                "daily_realized": self.daily_realized,
                "day": self.day,
                "day_start_equity": self.day_start_equity,
                "saved_at": _now_iso(),
            }
            self.state_path.write_text(json.dumps(payload, ensure_ascii=False))
        except Exception as e:
            self.log_event("erro", f"falha ao salvar estado: {e}", "error")

    def load_state(self):
        try:
            if not self.state_path.exists():
                return
            payload = json.loads(self.state_path.read_text())
            self.trades.extend(payload.get("trades", []))
            self.positions.extend(payload.get("positions", []))
            self.equity_curve.extend(payload.get("curve", []))
            self.daily_realized = float(payload.get("daily_realized", 0.0))
            self.day = payload.get("day", self.day)
            self.day_start_equity = float(payload.get("day_start_equity", self.day_start_equity))
            self._loaded_equity = float(payload.get("equity", self.cfg.starting_equity))
            self.log_event("estado", f"estado anterior carregado ({len(self.trades)} trades, "
                                     f"{len(self.positions)} posições abertas)")
        except Exception:
            pass

    @property
    def loaded_equity(self):
        return getattr(self, "_loaded_equity", float(self.cfg.starting_equity))