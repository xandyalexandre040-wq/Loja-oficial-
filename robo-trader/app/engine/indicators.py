"""
Indicadores técnicos em Python puro (sem lookahead: tudo usa apenas velas fechadas).
"""
from typing import List, Optional

Candle = dict  # {"t": ms, "o": float, "h": float, "l": float, "c": float, "v": float}


# ----------------------------- séries básicas -----------------------------

def sma(values: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= period:
            s -= values[i - period]
        if i >= period - 1:
            out[i] = s / period
    return out


def ema(values: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if len(values) < period:
        return out
    k = 2.0 / (period + 1.0)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1.0 - k)
        out[i] = prev
    return out


def rsi(closes: List[float], period: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) <= period:
        return out
    gains = losses = 0.0
    avg_g = avg_l = None
    for i in range(1, len(closes)):
        ch = closes[i] - closes[i - 1]
        g = max(ch, 0.0)
        l = max(-ch, 0.0)
        if i <= period:
            gains += g
            losses += l
            if i == period:
                avg_g, avg_l = gains / period, losses / period
                out[i] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1.0 + avg_g / avg_l)
        else:
            avg_g = (avg_g * (period - 1) + g) / period
            avg_l = (avg_l * (period - 1) + l) / period
            out[i] = 100.0 if avg_l == 0 else 100.0 - 100.0 / (1.0 + avg_g / avg_l)
    return out


def macd(closes: List[float], fast: int = 12, slow: int = 26, signal: int = 9):
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [(a - b) if a is not None and b is not None else None for a, b in zip(ef, es)]
    vals = [x for x in line if x is not None]
    sig_vals = ema(vals, signal)
    offset = len(line) - len(vals)
    sig: List[Optional[float]] = [None] * len(line)
    for j, v in enumerate(sig_vals):
        if v is not None:
            sig[offset + j] = v
    hist = [(l - s) if l is not None and s is not None else None for l, s in zip(line, sig)]
    return line, sig, hist


def bollinger(closes: List[float], period: int = 20, mult: float = 2.0):
    mid = sma(closes, period)
    up: List[Optional[float]] = [None] * len(closes)
    lo: List[Optional[float]] = [None] * len(closes)
    for i in range(period - 1, len(closes)):
        m = mid[i]
        window = closes[i - period + 1:i + 1]
        var = sum((x - m) ** 2 for x in window) / period
        sd = var ** 0.5
        up[i] = m + mult * sd
        lo[i] = m - mult * sd
    return up, mid, lo


def atr(candles: List[Candle], period: int = 14) -> List[Optional[float]]:
    n = len(candles)
    out: List[Optional[float]] = [None] * n
    if n <= period:
        return out
    trs = [0.0] * n
    for i in range(1, n):
        h, l, pc = candles[i]["h"], candles[i]["l"], candles[i - 1]["c"]
        trs[i] = max(h - l, abs(h - pc), abs(l - pc))
    prev = sum(trs[1:period + 1]) / period
    out[period] = prev
    for i in range(period + 1, n):
        prev = (prev * (period - 1) + trs[i]) / period
        out[i] = prev
    return out


def adx(candles: List[Candle], period: int = 14) -> List[Optional[float]]:
    n = len(candles)
    out: List[Optional[float]] = [None] * n
    if n < period * 2 + 2:
        return out
    trs = [0.0] * n
    pdm = [0.0] * n
    mdm = [0.0] * n
    for i in range(1, n):
        h, l = candles[i]["h"], candles[i]["l"]
        ph, pl, pc = candles[i - 1]["h"], candles[i - 1]["l"], candles[i - 1]["c"]
        trs[i] = max(h - l, abs(h - pc), abs(l - pc))
        up, dn = h - ph, l - pl
        pdm[i] = up if (up > dn and up > 0) else 0.0
        mdm[i] = dn if (dn > up and dn > 0) else 0.0
    atr_s = sum(trs[1:period + 1])
    pdm_s = sum(pdm[1:period + 1])
    mdm_s = sum(mdm[1:period + 1])
    dxs: List[Optional[float]] = [None] * n
    for i in range(period + 1, n):
        atr_s = atr_s - atr_s / period + trs[i]
        pdm_s = pdm_s - pdm_s / period + pdm[i]
        mdm_s = mdm_s - mdm_s / period + mdm[i]
        pdi = 100.0 * pdm_s / atr_s if atr_s else 0.0
        mdi = 100.0 * mdm_s / atr_s if atr_s else 0.0
        dxs[i] = 100.0 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) else 0.0
    first = next((i for i in range(period + 1, n) if dxs[i] is not None), None)
    if first is None:
        return out
    vals = [dxs[j] for j in range(first, first + period) if dxs[j] is not None]
    if len(vals) < period:
        return out
    a = sum(vals) / period
    out[first + period - 1] = a
    for i in range(first + period, n):
        if dxs[i] is None:
            continue
        a = (a * (period - 1) + dxs[i]) / period
        out[i] = a
    return out


def volume_sma(volumes: List[float], period: int = 20) -> List[Optional[float]]:
    return sma(volumes, period)


# ----------------------------- swings confirmados -----------------------------

def confirmed_swing_lows(candles: List[Candle], i: int, lookback: int = 60,
                         left: int = 2, right: int = 2) -> List[int]:
    """Índices de fundos confirmados até a vela i (usando `right` velas à direita já fechadas)."""
    out = []
    start = max(1, i - lookback)
    for j in range(start, i - right + 1):
        lo = candles[j]["l"]
        ok = True
        for k in range(1, left + 1):
            if candles[j - k]["l"] <= lo:
                ok = False
                break
        if ok:
            for k in range(1, right + 1):
                if candles[j + k]["l"] <= lo:
                    ok = False
                    break
        if ok:
            out.append(j)
    return out


def confirmed_swing_highs(candles: List[Candle], i: int, lookback: int = 60,
                          left: int = 2, right: int = 2) -> List[int]:
    out = []
    start = max(1, i - lookback)
    for j in range(start, i - right + 1):
        hi = candles[j]["h"]
        ok = True
        for k in range(1, left + 1):
            if candles[j - k]["h"] >= hi:
                ok = False
                break
        if ok:
            for k in range(1, right + 1):
                if candles[j + k]["h"] >= hi:
                    ok = False
                    break
        if ok:
            out.append(j)
    return out


# ----------------------------- classe agregadora -----------------------------

class Indicators:
    """Calcula todas as séries uma vez e fornece o contexto (ctx) de cada vela."""

    WARMUP = 210  # EMA200 + margem

    def __init__(self, candles: List[Candle]):
        self.candles = candles
        closes = [c["c"] for c in candles]
        vols = [c["v"] for c in candles]
        self.closes = closes
        self.ema20 = ema(closes, 20)
        self.ema50 = ema(closes, 50)
        self.ema200 = ema(closes, 200)
        self.sma5 = sma(closes, 5)
        self.sma200 = sma(closes, 200)
        self.rsi14 = rsi(closes, 14)
        self.rsi2 = rsi(closes, 2)
        self.macd_line, self.macd_sig, self.macd_hist = macd(closes)
        self.bb_up, self.bb_mid, self.bb_lo = bollinger(closes, 20, 2.0)
        self.atr = atr(candles, 14)
        self.adx = adx(candles, 14)
        self.vol_sma = volume_sma(vols, 20)

    def ctx(self, i: int) -> dict:
        c = self.candles[i]
        close = c["c"]
        a = self.atr[i]
        hi10 = max(x["h"] for x in self.candles[max(0, i - 9):i + 1])
        lo10 = min(x["l"] for x in self.candles[max(0, i - 9):i + 1])
        decline10 = (hi10 - close) / hi10 * 100.0 if hi10 else 0.0
        rally10 = (close - lo10) / lo10 * 100.0 if lo10 else 0.0
        win = self.candles[max(0, i - 39):i + 1]
        support = min(x["l"] for x in win)
        resistance = max(x["h"] for x in win)
        e50, e200 = self.ema50[i], self.ema200[i]
        if e50 is not None and e200 is not None:
            trend = 1 if (e50 > e200 and close > e50) else (-1 if (e50 < e200 and close < e50) else 0)
        else:
            trend = 0
        vol_sma = self.vol_sma[i]
        rvol = (c["v"] / vol_sma) if vol_sma else 1.0
        return {
            "i": i,
            "close": close,
            "atr": a if a is not None else close * 0.01,
            "rsi14": self.rsi14[i],
            "rsi2": self.rsi2[i],
            "rvol": rvol,
            "trend": trend,
            "decline10": decline10,
            "rally10": rally10,
            "support": support,
            "resistance": resistance,
            "dist_support_pct": (close - support) / close * 100.0 if close else 0.0,
            "dist_resist_pct": (resistance - close) / close * 100.0 if close else 0.0,
            "ema20": self.ema20[i],
            "ema50": e50,
            "ema200": e200,
            "sma200": self.sma200[i],
            "bb_up": self.bb_up[i],
            "bb_mid": self.bb_mid[i],
            "bb_lo": self.bb_lo[i],
            "macd_hist": self.macd_hist[i],
            "adx": self.adx[i],
        }