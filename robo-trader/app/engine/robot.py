"""
O ROBÔ — laço de operação automática em nuvem.

Ciclo (a cada vela nova):
1. busca candles (demo simulado OU exchange real via API pública);
2. gerencia posições abertas (stop / alvo / regras da estratégia / time stop);
3. avalia as 5 estratégias de padrões gráficos na vela que acabou de fechar;
4. se — e somente se — o dono autorizou (PIN), o auto-trade está ligado e não
   há bloqueio de risco: abre posição paper com gestão de risco;
5. registra sinais, trades, patrimônio e eventos para o painel/API.

Gatilhos de segurança: kill switch manual, limite de perda diária, limite de
posições, 1 posição por símbolo. O robô NUNCA movimenta dinheiro real por
si mesmo — saque/transferência não existem neste código.
"""
import asyncio
from typing import Dict, Optional

from ..exchanges.demo import DemoFeed
from ..exchanges.live import ExchangeFeed
from .broker import PaperBroker
from .indicators import Indicators
from .strategies import evaluate_all, pick_from


class Robot:
    def __init__(self, cfg, store):
        self.cfg = cfg
        self.store = store
        self.feeds: Dict[str, object] = {}
        self.last_candles: Dict[str, list] = {}
        self.last_bar_t: Dict[str, int] = {}
        self.broker = PaperBroker(cfg, store)
        self.task: Optional[asyncio.Task] = None
        self.running = False
        self.last_error: Optional[str] = None
        self.bars_processed = 0

    # ---------------- ciclo de vida ----------------

    def _make_feed(self, symbol: str):
        if self.cfg.data_mode == "demo":
            return DemoFeed(symbol, self.cfg.timeframe, seed=self.cfg.demo_seed, history=3000)
        return ExchangeFeed(self.cfg.exchange, symbol, self.cfg.timeframe, self.cfg.candle_limit)

    async def start(self, auto_trade: bool):
        if self.running:
            return {"ok": True, "msg": "robô já está rodando"}
        self.feeds = {}
        self.last_bar_t = {}
        self.running = True
        self.store.robot_running = True
        self.store.auto_trade = bool(auto_trade)
        self.store.killed = False
        self.store.kill_reason = None
        self.store.log_event(
            "robô",
            f"iniciado — análise: ON | auto-trade: {'ON (dono autorizou)' if auto_trade else 'OFF (somente análise)'}"
        )
        self.task = asyncio.create_task(self._loop())
        return {"ok": True}

    async def stop(self):
        self.running = False
        self.store.robot_running = False
        self.store.auto_trade = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None
        self.broker.save()
        self.store.log_event("robô", "parado")

    def kill(self, reason: str = "kill switch acionado pelo dono"):
        self.store.killed = True
        self.store.kill_reason = reason
        self.store.auto_trade = False
        self.store.log_event("KILL", reason, "error")

    def reload_feeds(self):
        """Após mudança de símbolo/timeframe em /api/config."""
        self.feeds = {}
        self.last_bar_t = {}

    # ---------------- laço principal ----------------

    async def _loop(self):
        interval = self.cfg.demo_candle_sec if self.cfg.data_mode == "demo" else self.cfg.poll_sec
        while self.running:
            try:
                await self._cycle()
                self.last_error = None
            except asyncio.CancelledError:
                raise
            except Exception as e:  # nunca derruba o robô por um erro de rede/dados
                self.last_error = str(e)
                self.store.log_event("erro", f"falha no ciclo: {e}", "error")
            await asyncio.sleep(interval)

    async def _cycle(self):
        for symbol in self.cfg.symbol_list:
            feed = self.feeds.get(symbol)
            if feed is None:
                feed = self.feeds[symbol] = self._make_feed(symbol)
            if self.cfg.data_mode == "demo":
                feed.step()
                candles = feed.history(600)  # demo: precisa de histórico p/ warmup
            else:
                candles = feed.get_candles(self.cfg.candle_limit)
            self.last_candles[symbol] = candles
            if len(candles) < Indicators.WARMUP + 20:
                continue
            i = len(candles) - 1
            t = candles[i]["t"]
            if self.last_bar_t.get(symbol) == t:
                continue  # mesma vela — nada novo
            self.last_bar_t[symbol] = t
            self.bars_processed += 1
            ind = Indicators(candles)

            # 1) gerencia posições abertas nesta vela
            self.broker.manage(symbol, candles, i, ind)

            # 2) avalia estratégias na vela que fechou
            sigs = evaluate_all(ind, i, self.cfg)
            sigs.sort(key=lambda s: -s["score"])

            # 3) decisão de operação
            blocked = None
            if self.store.killed:
                blocked = f"KILL SWITCH ativo ({self.store.kill_reason})"
            elif not self.store.auto_trade:
                blocked = "auto-trade desligado (dono não autorizou negociar)"
            else:
                self.store.roll_day(self.broker.equity)
                if self.store.daily_realized <= -self.cfg.daily_loss_limit * self.store.day_start_equity:
                    self.kill("limite de perda diária atingido")
                    blocked = "limite de perda diária atingido"

            best = None if blocked else pick_from(sigs, self.cfg)

            for s in sigs:
                s["t"] = t
                if blocked:
                    action, decision = "bloqueado", blocked
                elif s is best:
                    block = self.broker.open_blocks(symbol)
                    if block:
                        action, decision = "bloqueado", block
                    else:
                        pos = self.broker.open(s, symbol, candles, i)
                        if pos:
                            action, decision = "ABERTO", f"posição paper aberta (score {s['score']})"
                        else:
                            action, decision = "bloqueado", "gestão de risco recusou (stop muito largo / sem capital)"
                else:
                    action, decision = "observado", f"score {s['score']} — outro sinal teve prioridade ou ficou abaixo do mínimo {self.cfg.min_confluence_score}"
                self.store.add_signal(symbol, self.cfg.timeframe, s, action, decision)

            # 4) curva de patrimônio
            closes = {sym: cl[-1]["c"] for sym, cl in self.last_candles.items() if cl}
            total, unreal = self.broker.equity_value(closes)
            self.store.push_equity(t, total, unreal)
        self.broker.save()