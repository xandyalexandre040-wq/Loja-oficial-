"""
Estratégias de análise gráfica do robô.

Cada estratégia avalia a vela i (última fechada) e devolve um sinal com:
- side: "long"/"short"
- score: força da confluência (soma de confirmações)
- entry/stop/target e regra de saída
- score >= cfg.min_confluence_score -> elegível para operação automática

Fontes pesquisadas (2024–2026):
- Bulkowski: Estrela Matutina 78%, Engolfo de Baixa 79%, Estrela da Tarde 72%,
  Engolfo de Alta 63% com confirmação, Martelo 60% com confirmação.
- Larry Connors (RSI(2) + SMA200): ~73% de acerto no SPY 2000–2024, 81% em bull
  markets, profit factor ~1,65 (BacktestEverything, 2025).
- Bandas de Bollinger + RSI (dupla confirmação) em mercado lateral: 50–70%
  dependendo do regime (TitanFX, 2025).
- Estudo out-of-sample em cripto (2026, 10+ pares, 6 anos): trend following
  superou mean reversion após custos; divergência de histograma MACD foi a única
  família com significância estatística robusta (estudo de 14,3 milhões de testes).
"""
from typing import List, Optional

from .indicators import confirmed_swing_lows
from .patterns import detect

STRATEGIES = [
    {
        "id": "reversao_confluencia",
        "nome": "Reversão com Confluência",
        "tipo": "Padrões gráficos + confirmação",
        "desc": ("Detecta padrões de reversão (engolfo, martelo, estrela matutina, "
                 "três corvos...) com confiabilidade histórica >= limite e exige "
                 "vela de CONFIRMAÇÃO (follow-through) + confluências: movimento "
                 "prévio, volume acima da média, posição em suporte/resistência e "
                 "RSI extremo. Entrada no fechamento da vela de confirmação."),
        "fonte": "Bulkowski + estudos 2024–2026: reversão histórica de 60–79% nos melhores padrões, subindo com volume+suporte+follow-through",
    },
    {
        "id": "connors_rsi2",
        "nome": "Connors RSI(2) + Filtro de Tendência",
        "tipo": "Reversão à média a favor da tendência",
        "desc": ("Compra quedas extremas (RSI(2) <= 10) apenas com o preço acima da "
                 "SMA200 e EMA50 > EMA200 (tendência saudável). Saída quando o "
                 "RSI(2) normaliza (>= 70) ou após 20 velas. Score sobe com "
                 "extremos de RSI, volume de capitulação e fechamento acima da EMA50."),
        "fonte": "Larry Connors / backtests públicos SPY 2000–2024: ~73% de acerto (81% em bull market), PF ~1,65",
    },
    {
        "id": "bollinger_rsi",
        "nome": "Bollinger + RSI (dupla confirmação)",
        "tipo": "Reversão à média em lateralização",
        "desc": ("Compra quando a vela fecha abaixo da banda inferior E RSI(14) < 32, "
                 "somente em mercado lateral (ADX < 22). Alvo: banda central. "
                 "Stop: 1,5 ATR abaixo da banda inferior."),
        "fonte": "Estudos de Bollinger 2025: reversão à média 50–55%; dupla confirmação + filtro de regime (ADX) melhora a taxa",
    },
    {
        "id": "tendencia_pullback",
        "nome": "Tendência + Pullback na EMA20",
        "tipo": "Trend following",
        "desc": ("Compra pullbacks até a EMA20 com tendência confirmada (EMA50 > EMA200), "
                 "bônus se aparecer padrão de reversão ou volume. Stop abaixo do swing; "
                 "trailing stop de 2,5 ATR."),
        "fonte": "Estudo out-of-sample cripto 2026: trend following foi o que melhor sobreviveu após custos",
    },
    {
        "id": "macd_divergencia",
        "nome": "Divergência MACD (histograma)",
        "tipo": "Divergência / exaustão",
        "desc": ("Compra quando o preço forma fundo mais baixo e o histograma do MACD "
                 "forma fundo mais alto (vendedores perdendo força), com histograma "
                 "subindo ainda negativo. Alvo 2R, breakeven em 1R."),
        "fonte": "Estudo EdgeTools (14,3M de testes, Bonferroni): divergência de histograma MACD = edge estatisticamente mais significativo",
    },
]

EVALUATORS = {}


def _signal(strategy_id, side, score, entry, stop, target, reason,
            pattern=None, nome_pt=None, reliability=None, exit_rule=None):
    return {
        "strategy": strategy_id,
        "side": side,
        "score": round(score, 2),
        "entry": entry,
        "stop": stop,
        "target": target,
        "reason": reason,
        "pattern": pattern,
        "nome_pt": nome_pt,
        "reliability": reliability,
        "exit_rule": exit_rule or {"kind": "padrao", "time_stop": 96},
    }


# --------------------------------------------------------------------------
# 1) Reversão com confluência de padrões gráficos
# --------------------------------------------------------------------------
def strat_reversao(ind, i, cfg):
    """
    Padrão detectado na vela i-1; entrada na vela i (fechamento) SOMENTE com
    vela de confirmação (follow-through). Estudos 2024–2026: padrões sem
    follow-through falham >60% das vezes; com ele, ~30%.
    """
    candles = ind.candles
    if i < 5:
        return None
    c_now = candles[i]
    c_pat = candles[i - 1]
    ctx = ind.ctx(i - 1)  # contexto no momento do padrão
    pats = detect(candles, i - 1, ctx)
    if not pats:
        return None
    # ---- gate de confirmação (follow-through) ----
    vol_sma_now = ind.vol_sma[i]
    rvol_now = (c_now["v"] / vol_sma_now) if vol_sma_now else 1.0
    confirm = c_now["c"] > c_pat["c"] and (c_now["c"] > c_now["o"] or rvol_now >= 1.2)
    if not confirm:
        return None
    best = None
    for p in pats:
        if p["reliability"] < cfg.min_pattern_reliability:
            continue
        side = p["side"]
        if side == "short" and not cfg.allow_short:
            continue
        # padrão de reversão exige movimento prévio a reverter
        if side == "long" and ctx["decline10"] < 2.0:
            continue
        if side == "short" and ctx["rally10"] < 2.0:
            continue
        score = 1.0 + p["reliability"] + 0.5  # +0.5 pela vela de confirmação
        tags = [p["nome_pt"], "confirmação"]
        if ctx["rvol"] >= 1.3 or rvol_now >= 1.3:
            score += 1.0
            tags.append(f"volume {max(ctx['rvol'], rvol_now):.1f}x a média")
        if side == "long" and ctx["dist_support_pct"] <= 2.5:
            score += 1.0
            tags.append("perto do suporte")
        if side == "short" and ctx["dist_resist_pct"] <= 2.5:
            score += 1.0
            tags.append("perto da resistência")
        if side == "long" and ctx["rsi14"] is not None and ctx["rsi14"] <= 38:
            score += 0.5
            tags.append(f"RSI {ctx['rsi14']:.0f} (sobrevendido)")
        if side == "short" and ctx["rsi14"] is not None and ctx["rsi14"] >= 62:
            score += 0.5
            tags.append(f"RSI {ctx['rsi14']:.0f} (sobrecomprado)")
        if best is None or score > best[0]:
            best = (score, p, tags)
    if best is None:
        return None
    score, p, tags = best
    entry = c_now["c"]
    a = ctx["atr"]
    win_lows = [candles[k]["l"] for k in range(max(0, i - 3), i)]
    win_highs = [candles[k]["h"] for k in range(max(0, i - 3), i)]
    if p["side"] == "long":
        stop = min(win_lows) - 0.5 * a
        if entry - stop <= 0:
            return None
        target = entry + cfg.take_profit_r * (entry - stop)
    else:
        stop = max(win_highs) + 0.5 * a
        if stop - entry <= 0:
            return None
        target = entry - cfg.take_profit_r * (stop - entry)
    reason = f"{p['nome_pt']}: " + ", ".join(tags)
    return _signal("reversao_confluencia", p["side"], score, entry, stop, target, reason,
                   pattern=p["pattern"], nome_pt=p["nome_pt"], reliability=p["reliability"],
                   exit_rule={"kind": "padrao", "be_at_r": 1.0, "time_stop": cfg.max_hold_bars})


# --------------------------------------------------------------------------
# 2) Connors RSI(2) + filtro SMA200
# --------------------------------------------------------------------------
def strat_connors(ind, i, cfg):
    """Connors clássico endurecido: RSI(2)<=10 + acima da SMA200 + saúde de
    tendência obrigatória (EMA50>EMA200). Saída: RSI(2)>=65, fechamento acima
    da SMA5 (saída clássica de Connors) ou 20 velas."""
    if i < 210:
        return None
    ctx = ind.ctx(i)
    c = ind.candles[i]
    if ctx["sma200"] is None or ctx["rsi2"] is None:
        return None
    if c["c"] <= ctx["sma200"] or ctx["rsi2"] > 10.0:
        return None
    e50, e200 = ctx["ema50"], ctx["ema200"]
    if e50 is None or e200 is None or e50 <= e200:
        return None  # tendência precisa estar saudável
    score = 1.0
    tags = [f"RSI(2)={ctx['rsi2']:.1f}, acima da SMA200, EMA50>EMA200"]
    if ctx["rsi2"] <= 5.0:
        score += 0.5
        tags.append("extremo (<=5)")
    if ctx["rsi2"] <= 3.0:
        score += 0.5
        tags.append("pânico (<=3)")
    if ctx["trend"] == 1:
        score += 0.5
        tags.append("fechamento acima da EMA50")
    vol_sma = ind.vol_sma[i]
    rvol = (c["v"] / vol_sma) if vol_sma else 1.0
    if rvol >= 1.2:
        score += 0.5
        tags.append("volume de capitulação")
    entry = c["c"]
    a = ctx["atr"]
    stop = min(ind.candles[k]["l"] for k in range(i - 4, i + 1)) - 1.0 * a
    if entry - stop <= 0:
        return None
    target = entry + 1.5 * (entry - stop)
    return _signal("connors_rsi2", "long", score, entry, stop, target,
                   "Connors: " + ", ".join(tags),
                   exit_rule={"kind": "connors", "rsi2_exit": 70.0, "time_stop": 20})


# --------------------------------------------------------------------------
# 3) Bollinger + RSI (mercado lateral)
# --------------------------------------------------------------------------
def strat_bollinger(ind, i, cfg):
    ctx = ind.ctx(i)
    c = ind.candles[i]
    if ctx["bb_lo"] is None or ctx["adx"] is None or ctx["rsi14"] is None:
        return None
    # regime de lateralização: inclinação da EMA50 near-zero OU ADX fraco
    e50_now = ctx["ema50"]
    e50_prev = ind.ema50[i - 10] if i >= 10 else None
    if e50_now is None or e50_prev is None:
        return None
    slope = abs(e50_now - e50_prev) / e50_prev
    sideways = slope < 0.004 or ctx["adx"] < 20.0
    if not sideways or ctx["adx"] >= 32.0:
        return None  # só em lateralização / sem tendência forte
    if c["c"] <= ctx["bb_lo"] and ctx["rsi14"] < 32.0:
        score = 1.5
        tags = [f"fechou abaixo da banda inferior, RSI {ctx['rsi14']:.0f}"]
        if ctx["rsi14"] < 25.0:
            score += 0.5
            tags.append("RSI extremo")
        if ctx["bb_mid"] and (ctx["bb_mid"] - ctx["bb_lo"]) / ctx["bb_mid"] < 0.03:
            score += 0.5
            tags.append("banda estreita (squeeze)")
        if ctx["adx"] < 20.0:
            score += 0.25
        entry = c["c"]
        a = ctx["atr"]
        stop = ctx["bb_lo"] - 1.5 * a
        if entry - stop <= 0:
            return None
        target = ctx["bb_mid"] if ctx["bb_mid"] > entry else entry + (entry - stop)
        return _signal("bollinger_rsi", "long", score, entry, stop, target,
                       "Bollinger+RSI: " + ", ".join(tags),
                       exit_rule={"kind": "bollinger", "time_stop": cfg.max_hold_bars})
    return None


# --------------------------------------------------------------------------
# 4) Tendência + pullback na EMA20
# --------------------------------------------------------------------------
def strat_tendencia(ind, i, cfg):
    if i < 220:
        return None
    ctx = ind.ctx(i)
    c = ind.candles[i]
    e20, e50, e200 = ctx["ema20"], ctx["ema50"], ctx["ema200"]
    if e20 is None or e50 is None or e200 is None:
        return None
    if not (e50 > e200 and e20 > e50):
        return None  # tendência de alta não confirmada
    e200_prev = ind.ema200[i - 10]
    if e200_prev is None or e200 <= e200_prev:
        return None  # EMA200 precisa estar subindo
    if c["l"] > e20 * 1.002:
        return None  # sem pullback até a EMA20
    if c["c"] < e20:
        return None  # exige fechamento DE VOLTA acima da EMA20 (repique confirmado)
    if c["c"] <= c["o"]:
        return None  # exige vela de repique (bullish) — não catch a faca caindo
    if ctx["rsi14"] is None or ctx["rsi14"] >= 62:
        return None
    score = 1.5
    tags = ["pullback na EMA20 com fechamento de volta acima, EMA200 subindo"]
    pats = [p for p in detect(ind.candles, i, ctx) if p["side"] == "long"]
    good = [p for p in pats if p["reliability"] >= cfg.min_pattern_reliability]
    best = None
    if good:
        best = max(good, key=lambda p: p["reliability"])
        score += 1.0
        tags.append(f"padrão {best['nome_pt']}")
    vol_sma = ind.vol_sma[i]
    rvol = (c["v"] / vol_sma) if vol_sma else 1.0
    if rvol >= 1.2:
        score += 0.5
        tags.append("volume reforçando")
    if ctx["rsi14"] < 45:
        score += 0.5
        tags.append("RSI resfriado")
    entry = c["c"]
    a = ctx["atr"]
    stop = min(ind.candles[k]["l"] for k in range(i - 4, i + 1)) - 0.5 * a
    if entry - stop <= 0:
        return None
    target = entry + cfg.take_profit_r * (entry - stop)
    return _signal("tendencia_pullback", "long", score, entry, stop, target,
                   "Tendência: " + ", ".join(tags),
                   pattern=best["pattern"] if best else None,
                   nome_pt=best["nome_pt"] if best else None,
                   reliability=best["reliability"] if best else None,
                   exit_rule={"kind": "trail", "atr_mult": 2.5, "be_at_r": 1.0,
                              "time_stop": cfg.max_hold_bars})


# --------------------------------------------------------------------------
# 5) Divergência MACD (histograma)
# --------------------------------------------------------------------------
def strat_macd_div(ind, i, cfg):
    if i < 210:
        return None
    hist = ind.macd_hist
    ctx = ind.ctx(i)
    # exige reversão de momentum CONFIRMADA (histograma cruzou para cima de zero)
    if hist[i] is None or hist[i - 1] is None or hist[i] <= 0 or hist[i] <= hist[i - 1]:
        return None
    # só no contexto de bull market de longo prazo (crypto é long-biased; o estudo
    # encontrou significância maior no lado comprador em ativos em tendência)
    if ctx["sma200"] is None or ctx["close"] <= ctx["sma200"]:
        return None
    if ctx["rsi14"] is None or ctx["rsi14"] >= 55:
        return None
    swing_lows = confirmed_swing_lows(ind.candles, i, lookback=60)
    pairs = []
    if len(swing_lows) >= 2:
        pairs.append((swing_lows[-2], swing_lows[-1]))
    if len(swing_lows) >= 3:
        pairs.append((swing_lows[-3], swing_lows[-1]))
    found = None
    for j1, j2 in pairs:
        if hist[j1] is None or hist[j2] is None:
            continue
        if ind.candles[j2]["c"] < ind.candles[j1]["c"] and hist[j2] > hist[j1]:
            found = (j1, j2)
            break
    if found is None:
        return None
    j1, j2 = found
    score = 2.0
    tags = ["fundo mais baixo no preço + fundo mais alto no histograma MACD"]
    if ctx["decline10"] >= 4.0:
        score += 0.5
        tags.append("queda recente relevante")
    if ctx["rvol"] >= 1.2:
        score += 0.5
        tags.append("volume na vela atual")
    entry = ctx["close"]
    a = ctx["atr"]
    stop = min(ind.candles[j2]["l"], min(ind.candles[k]["l"] for k in range(i - 2, i + 1))) - 0.5 * a
    if entry - stop <= 0:
        return None
    target = entry + cfg.take_profit_r * (entry - stop)
    return _signal("macd_divergencia", "long", score, entry, stop, target,
                   "Divergência MACD: " + ", ".join(tags),
                   exit_rule={"kind": "padrao", "be_at_r": 1.0, "time_stop": 60})


EVALUATORS = {
    "reversao_confluencia": strat_reversao,
    "connors_rsi2": strat_connors,
    "bollinger_rsi": strat_bollinger,
    "tendencia_pullback": strat_tendencia,
    "macd_divergencia": strat_macd_div,
}


def evaluate_all(ind, i, cfg) -> List[dict]:
    """Avalia todas as estratégias na vela i. Retorna lista de sinais gerados."""
    sigs = []
    for meta in STRATEGIES:
        fn = EVALUATORS.get(meta["id"])
        if fn is None:
            continue
        try:
            s = fn(ind, i, cfg)
        except Exception:
            s = None
        if s:
            s["strategy_name"] = meta["nome"]
            sigs.append(s)
    return sigs


def pick_from(sigs: List[dict], cfg) -> Optional[dict]:
    """
    Voto de confluência do robô: dá +0,25 (máx +0,5) ao sinal quando OUTRA
    estratégia também dispara na mesma vela no mesmo lado — agreements entre
    métodos independentes são o filtro mais robusto conhecido.
    Modifica os scores da lista recebida (mesmos objetos).
    """
    if not sigs:
        return None
    for s in sigs:
        agreeing = [t for t in sigs
                    if t is not s and t["side"] == s["side"]
                    and t["score"] >= cfg.min_confluence_score * 0.7]
        if agreeing:
            bonus = 0.25 * min(len(agreeing), 2)
            s["score"] = round(s["score"] + bonus, 2)
            s["reason"] = s.get("reason", "") + " (voto: " + ", ".join(t["strategy"] for t in agreeing) + ")"
    eligible = [s for s in sigs if s["score"] >= cfg.min_confluence_score]
    if not eligible:
        return None
    return max(eligible, key=lambda s: s["score"])


def pick_ensemble_signal(ind, i, cfg) -> Optional[dict]:
    return pick_from(evaluate_all(ind, i, cfg), cfg)


def best_signal(ind, i, cfg) -> Optional[dict]:
    """Alias compatível: melhor sinal acima do score mínimo (com voto)."""
    return pick_ensemble_signal(ind, i, cfg)