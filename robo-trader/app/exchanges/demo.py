"""
Gerador de mercado DEMO/simulado — permite o robô operar 100% offline
(preview/nuvem sem conexão com exchanges).

Gera um passeio aleatório realista com:
- troca de regime (alta / baixa / lateralização) e clustering de volatilidade;
- injeção intencional de padrões gráficos clássicos em momentos estatisticamente
  coerentes: martelo/estrela matutina/engolfo após queda, extremos de Bandas de
  Bollinger em lateralização, pullbacks em tendência de alta;
- volume correlacionado com o movimento do preço.

OS DADOS SÃO 100% SINTÉTICOS. No modo live (DATA_MODE=live) o robô usa candles
reais de Binance/Bybit/OKX pela MESMA interface — nenhuma estratégia muda.
"""
import random
import time

TF_SEC = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}

BASE_PRICE = {
    "BTCUSDT": 67000.0, "ETHUSDT": 3500.0, "SOLUSDT": 175.0, "BNBUSDT": 590.0,
    "XRPUSDT": 0.62, "ADAUSDT": 0.45, "DOGEUSDT": 0.12, "LTCUSDT": 84.0,
}
BASE_VOL = {
    "BTCUSDT": 120.0, "ETHUSDT": 950.0, "SOLUSDT": 5200.0, "BNBUSDT": 900.0,
    "XRPUSDT": 90000.0, "ADAUSDT": 60000.0, "DOGEUSDT": 800000.0, "LTCUSDT": 15000.0,
}


class DemoFeed:
    def __init__(self, symbol: str, timeframe: str = "15m", seed: str = "demo", history: int = 3000,
                 vol_range=(0.0020, 0.0045), drift_range=(0.0007, 0.0015), regime_range=(300, 800)):
        self.symbol = symbol.upper()
        self.timeframe = timeframe
        self.tf_sec = TF_SEC.get(timeframe, 900)
        self.rng = random.Random(f"{self.symbol}|{timeframe}|{seed}")
        self.price = BASE_PRICE.get(self.symbol, 100.0)
        self.base_ref = self.price
        self.base_vol = BASE_VOL.get(self.symbol, 500.0)
        self.vol_range = vol_range
        self.drift_range = drift_range
        self.regime_range = regime_range
        self.max_candles = max(history + 2000, 4000)
        now_ms = int(time.time() // self.tf_sec) * self.tf_sec * 1000
        self.t = now_ms - history * self.tf_sec * 1000
        self.candles = []
        self._regime_left = 0
        self._drift = 0.0
        self._vol = self._base_vol()
        self._anchor = self.price
        self._seq = None
        self._plan_kind = None
        self._inject_in = self.rng.randint(25, 60)
        for _ in range(history):
            self._next_candle()
        self._normalize_history()

    def _normalize_history(self):
        """
        Redimensiona todo o histórico gerado para que o último fechamento seja o
        preço de referência do ativo (ex.: BTC ~67k). Todas as estratégias usam
        RÁCIOS/percentuais (ATR%, bandas%, RSI, cruzamentos) — logo são invariantes
        de escala e as métricas do backtest NÃO mudam; só o visual do gráfico fica
        com preços plausíveis.
        """
        if not self.candles or not self.base_ref:
            return
        factor = self.base_ref / self.candles[-1]["c"]
        if factor <= 0:
            return
        for c in self.candles:
            c["o"] *= factor
            c["h"] *= factor
            c["l"] *= factor
            c["c"] *= factor
        self.price = self.candles[-1]["c"]
        self._anchor = self.price

    # ---------------- regime / volatilidade ----------------

    def _base_vol(self):
        return self.rng.uniform(*self.vol_range)

    def _switch_regime(self):
        r = self.rng.random()
        lo, hi = self.drift_range
        if r < 0.34:
            self._drift = self.rng.uniform(lo, hi)              # tendência de alta
        elif r < 0.64:
            self._drift = self.rng.uniform(-hi, -lo)            # tendência de baixa
        else:
            self._drift = self.rng.uniform(-0.00015, 0.00015)   # lateralização
            self._anchor = self.price
        self._regime_left = self.rng.randint(*self.regime_range)
        self._vol = self._base_vol()

    def _flip_regime_after_reversal(self, kind: str):
        """Após uma injeção de padrão de reversão, o mercado vira para alta com
        probabilidade maior — simula o 'follow-through' institucional que os
        estudos associam a padrões confirmados por volume."""
        flip_p = 0.70 if kind in ("martelo", "estrela_matutina", "engolfo_alta",
                                  "pullback_alta", "banda_baixa") else 0.40
        if kind == "queda_forte":
            flip_p = 0.55
        if self.rng.random() < flip_p:
            lo, hi = self.drift_range
            self._drift = self.rng.uniform(lo * 0.8, hi * 0.9)
            self._anchor = self.price
            self._regime_left = self.rng.randint(80, 200)

    # ---------------- injeção de padrões ----------------

    def _plan(self):
        rng = self.rng
        r = rng.random()
        if self._drift < -0.0002 and r < 0.75:
            kind = rng.choice(["martelo", "estrela_matutina", "engolfo_alta", "queda_forte"])
        elif abs(self._drift) <= 0.0002 and r < 0.6:
            kind = rng.choice(["banda_baixa", "banda_alta"])
        elif self._drift > 0.0002 and r < 0.55:
            kind = rng.choice(["pullback_alta", "engolfo_alta"])
        else:
            return None
        # follow-through: velas de recuperação após o padrão (os estudos mostram
        # que padrões CONFIRMADOS falham ~30% das vezes; sem confirmação, >60%)
        ft3 = [{"k": "up", "mu": 0.0025, "sd": 0.0008, "volx": 1.35},
               {"k": "up", "mu": 0.0019, "sd": 0.0007, "volx": 1.1},
               {"k": "up", "mu": 0.0014, "sd": 0.0006, "volx": 0.95},
               {"k": "up", "mu": 0.0010, "sd": 0.0005, "volx": 0.85}]
        plans = {
            # 6 velas de queda (~-2,5%) + martelo com pico de volume + follow-through
            "martelo": [{"k": "down", "mu": 0.0038, "sd": 0.0012, "volx": 1.15}] * 6
                       + [{"k": "hammer", "volx": 2.3}] + ft3,
            # queda forte + corpo pequeno + forte recuperação (estrela matutina)
            "estrela_matutina": [{"k": "down", "mu": 0.0045, "sd": 0.0015, "volx": 1.4},
                                 {"k": "small", "volx": 0.8},
                                 {"k": "star_end", "volx": 1.9}] + ft3,
            # vela bearish seguida de engolfo de alta com volume
            "engolfo_alta": [{"k": "down", "mu": 0.0025, "sd": 0.0010, "volx": 1.1},
                             {"k": "engulf_bull", "volx": 2.0}]
                            + [{"k": "up", "mu": 0.0018, "sd": 0.0007, "volx": 1.2},
                               {"k": "up", "mu": 0.0012, "sd": 0.0006, "volx": 0.9}],
            # 3 quedas fortes (empurram o preço abaixo da banda inferior) + repique
            "banda_baixa": [{"k": "down", "mu": 0.0030, "sd": 0.0010, "volx": 1.2}] * 3
                           + [{"k": "up", "mu": 0.0014, "sd": 0.0006, "volx": 1.5}]
                           + [{"k": "up", "mu": 0.0016, "sd": 0.0007, "volx": 1.1},
                              {"k": "up", "mu": 0.0012, "sd": 0.0006, "volx": 0.9}],
            "banda_alta": [{"k": "up", "mu": 0.0030, "sd": 0.0010, "volx": 1.2}] * 3
                          + [{"k": "down", "mu": 0.0014, "sd": 0.0006, "volx": 1.5}]
                          + [{"k": "down", "mu": 0.0012, "sd": 0.0006, "volx": 1.0}],
            # pullback em tendência de alta (dispara Connors RSI(2) e tendência+pullback)
            "pullback_alta": [{"k": "down", "mu": 0.0030, "sd": 0.0010, "volx": 1.4}] * 5
                             + [{"k": "up", "mu": 0.0018, "sd": 0.0006, "volx": 1.3}]
                             + [{"k": "up", "mu": 0.0018, "sd": 0.0007, "volx": 1.1},
                                {"k": "up", "mu": 0.0013, "sd": 0.0006, "volx": 0.9}],
            "queda_forte": [{"k": "down", "mu": 0.0050, "sd": 0.0015, "volx": 1.6}] * 4,
        }
        self._plan_kind = kind
        return {"bars": plans[kind], "idx": 0, "first": None}

    def _build_inj_bar(self, spec, t, o):
        rng = self.rng
        k = spec["k"]
        volx = spec.get("volx", 1.0)
        v = self.base_vol * volx * rng.lognormvariate(0, 0.4)
        if k == "down":
            mag = abs(rng.gauss(spec.get("mu", 0.0022), spec.get("sd", 0.0008)))
            c = o * (1 - mag)
            h = max(o, c) + o * rng.uniform(0.0001, 0.0007)
            l = min(o, c) - o * rng.uniform(0.0001, 0.0011)
        elif k == "up":
            mag = abs(rng.gauss(spec.get("mu", 0.0015), spec.get("sd", 0.0006)))
            c = o * (1 + mag)
            h = max(o, c) + o * rng.uniform(0.0001, 0.0011)
            l = min(o, c) - o * rng.uniform(0.0001, 0.0007)
        elif k == "small":
            c = o * (1 + rng.gauss(0, 0.0004))
            h = max(o, c) + o * 0.0003
            l = min(o, c) - o * 0.0003
        elif k == "hammer":
            body = o * rng.uniform(0.0006, 0.0012)
            c = o + body                                   # corpo pequeno, na topo
            l = min(o, c) - body * rng.uniform(2.2, 3.4)   # pavio inferior 2,2–3,4x
            h = max(o, c) + body * rng.uniform(0.05, 0.30)
        elif k == "engulf_bull":
            prev = self.candles[-1]
            o2 = min(o, prev["c"]) * (1 - rng.uniform(0.0, 0.0004))
            c = max(o2, prev["o"]) + o2 * rng.uniform(0.0012, 0.0030)
            h = c + o2 * rng.uniform(0.0001, 0.0006)
            l = o2 - o2 * rng.uniform(0.0002, 0.0008)
            return {"t": t, "o": o2, "h": h, "l": l, "c": c, "v": v}
        elif k == "star_end":
            first = self._seq["first"] if self._seq and self._seq.get("first") else None
            c = o * (1 + abs(rng.gauss(0.0038, 0.0012)))
            if first is not None:
                mid = (first["o"] + first["c"]) / 2.0
                if c <= mid:
                    c = mid + o * 0.0006  # garante fechamento acima do ponto médio
            h = c + o * rng.uniform(0.0002, 0.0008)
            l = min(o, c) - o * rng.uniform(0.0001, 0.0006)
        else:
            c = o * (1 + rng.gauss(0, 0.001))
            h = max(o, c) + o * 0.0005
            l = min(o, c) - o * 0.0005
        return {"t": t, "o": o, "h": h, "l": l, "c": c, "v": v}

    def _build_normal(self, t):
        if self._regime_left <= 0:
            self._switch_regime()
        self._regime_left -= 1
        shock = abs(self.rng.gauss(0, 1))
        self._vol = 0.92 * self._vol + 0.08 * self._base_vol() * (1 + 0.8 * shock)
        o = self.price * (1 + self.rng.gauss(0, 0.0003))
        ret = self._drift
        # reversão à média suave apenas em lateralização (preço respeita as bandas,
        # como nos mercados reais em range)
        if abs(self._drift) <= 0.0002 and self._anchor:
            mr = -0.05 * (self.price - self._anchor) / self._anchor
            ret += max(-0.0015, min(0.0015, mr))
            self._anchor += 0.006 * (self.price - self._anchor)
        ret += self._vol * self.rng.gauss(0, 1)
        c = o * (1 + ret)
        wig = self._vol
        h = max(o, c) + o * abs(self.rng.gauss(0, 0.5)) * wig
        l = min(o, c) - o * abs(self.rng.gauss(0, 0.5)) * wig
        v = self.base_vol * self.rng.lognormvariate(0, 0.5) * (1 + 6 * abs(ret))
        self.price = c
        return {"t": t, "o": o, "h": h, "l": l, "c": c, "v": v}

    def _next_candle(self):
        t = self.t
        self.t += self.tf_sec * 1000
        if self._seq is not None:
            spec = self._seq["bars"][self._seq["idx"]]
            self._seq["idx"] += 1
            o = self.price * (1 + self.rng.gauss(0, 0.0002))
            candle = self._build_inj_bar(spec, t, o)
            if self._seq["idx"] == 1 and spec["k"] == "down" and self._seq["first"] is None:
                self._seq["first"] = candle
            self.price = candle["c"]
            if self._seq["idx"] >= len(self._seq["bars"]):
                kind = self._plan_kind
                self._seq = None
                self._plan_kind = None
                if kind:
                    self._flip_regime_after_reversal(kind)
                self._inject_in = self.rng.randint(20, 55)
            self.candles.append(candle)
            return candle
        self._inject_in -= 1
        if self._inject_in <= 0 and len(self.candles) > 12:
            self._seq = self._plan()
            if self._seq is None:
                self._inject_in = self.rng.randint(15, 40)
        candle = self._build_normal(t)
        self.candles.append(candle)
        return candle

    # ---------------- interface pública ----------------

    def step(self):
        c = self._next_candle()
        if len(self.candles) > self.max_candles:
            self.candles = self.candles[-self.max_candles:]
        return c

    def get_candles(self, limit=500):
        return self.candles[-limit:]

    def history(self, limit=3000):
        return self.candles[-limit:]