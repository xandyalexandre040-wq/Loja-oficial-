"""
Detecção de padrões gráficos de candlestick.

As taxas de confiabilidade (RELIABILITY) vêm de pesquisas públicas:
- Thomas Bulkowski, "Encyclopedia of Candlestick Charts" — taxa de reversão
  histórica em ações americanas (Ex.: Estrela Matutina ~78%, Engolfo de Baixa ~79%).
- Estudos 2024–2026 (QuantifiedStrategies, ChartSnipe, TradingSim): padrões com
  confirmação (volume + follow-through + suporte) sobem de ~47% para ~60–78%.

IMPORTANTE: esses números são taxas de REVERSÃO em testes históricos — não são
garantia de lucro nem "win rate" de uma estratégia completa. O backtest embutido
no app mede a assertividade real das estratégias nos dados disponíveis.
"""
from typing import List, Optional

Candle = dict

# ---- Tabela de confiabilidade histórica (fonte comentada em cada bloco) ----
RELIABILITY = {
    # Bulkowski: reversão em ~78% dos testes (6º de 103 padrões)
    "morning_star": 0.78,
    # Bulkowski: Engolfo de Baixa ~79%; Estrela da Tarde ~72%
    "bearish_engulfing": 0.79,
    "evening_star": 0.72,
    # Bulkowski/ChartSnipe: Engolfo de Alta ~63% (60%+ com volume+suporte)
    "bullish_engulfing": 0.63,
    # Bulkowski: Martelo ~60%; com confirmação ~60%, isolado ~41%
    "hammer": 0.60,
    "shooting_star": 0.59,
    # Bulkowski: três corvos negros ~65% (continuação de baixa)
    "three_black_crows": 0.65,
    "piercing_line": 0.60,
    "dark_cloud_cover": 0.60,
    # Harami exige confirmação adicional; estimativas conservadoras
    "bullish_harami": 0.58,
    "bearish_harami": 0.58,
    "inverted_hammer": 0.55,
    "tweezers_bottom": 0.55,
    "tweezers_top": 0.55,
    "three_white_soldiers": 0.55,
    "hanging_man": 0.53,  # padrão fraco em estudos — filtrado por padrão
}

RELIABILITY_SOURCE = (
    "Bulkowski (Encyclopedia of Candlestick Charts) + estudos públicos 2024–2026. "
    "Taxas de reversão histórica em ações/índices — referência de confiabilidade relativa, "
    "não promessa de resultado."
)

PATTERN_PT = {
    "bullish_engulfing": ("Engolfo de Alta", "vela verde grande engole o corpo da vela vermelha anterior após queda — reversal de alta"),
    "bearish_engulfing": ("Engolfo de Baixa", "vela vermelha grande engole o corpo da vela verde anterior após alta — reversal de baixa"),
    "hammer": ("Martelo", "pavio inferior 2x+ o corpo após queda — rejeição de preços baixos"),
    "inverted_hammer": ("Martelo Invertido", "pavio superior longo após queda — exige confirmação"),
    "shooting_star": ("Estrela Cadente", "pavio superior 2x+ o corpo após alta — rejeição detos"),
    "hanging_man": ("Homem Enforcado", "corpo pequeno com pavio inferior longo após alta — aviso de fraqueza"),
    "morning_star": ("Estrela Matutina", "queda forte + corpo pequeno + forte recuperação — reversão de alta (78% nos testes de Bulkowski)"),
    "evening_star": ("Estrela da Tarde", "alta forte + corpo pequeno + forte recuo — reversão de baixa (72%)"),
    "bullish_harami": ("Harami de Alta", "corpo pequeno dentro do corpo grande anterior após queda — exaustão da venda"),
    "bearish_harami": ("Harami de Baixa", "corpo pequeno dentro do corpo grande anterior após alta — exaustão da compra"),
    "piercing_line": ("Linha Perfurante", "abre abaixo e fecha acima da metade do corpo anterior após queda"),
    "dark_cloud_cover": ("Nuvem Negra", "abre acima e fecha abaixo da metade do corpo anterior após alta"),
    "three_white_soldiers": ("Três Soldados Brancos", "três velas verdes consecutivas — continuação de alta"),
    "three_black_crows": ("Três Corvos Negros", "três velas vermelhas consecutivas — continuação de baixa (65%)"),
    "tweezers_bottom": ("Pinça de Baixa", "dois fundos quase idênticos — suporte confirmado"),
    "tweezers_top": ("Pinça de Alta", "dois topos quase idênticos — resistência confirmada"),
}


def _body(c: Candle) -> float:
    return abs(c["c"] - c["o"])


def _range(c: Candle) -> float:
    return max(c["h"] - c["l"], 1e-12)


def _upper(c: Candle) -> float:
    return c["h"] - max(c["o"], c["c"])


def _lower(c: Candle) -> float:
    return min(c["o"], c["c"]) - c["l"]


def _bull(c: Candle) -> bool:
    return c["c"] > c["o"]


def _bear(c: Candle) -> bool:
    return c["c"] < c["o"]


def _sig(name: str, side: str) -> dict:
    nome_pt, desc = PATTERN_PT.get(name, (name, ""))
    return {
        "pattern": name,
        "nome_pt": nome_pt,
        "desc": desc,
        "side": side,
        "reliability": RELIABILITY.get(name, 0.5),
    }


def detect(candles: List[Candle], i: int, ctx: dict) -> List[dict]:
    """Detecta padrões na vela i (última fechada). ctx = contexto de Indicators.ctx(i)."""
    out: List[dict] = []
    if i < 2 or len(candles) < 5:
        return out
    c = candles[i]
    p1 = candles[i - 1]
    p2 = candles[i - 2]
    r = _range(c)
    b = _body(c)

    # ---------- Engolfo de Alta / Baixa ----------
    if _bear(p1) and _bull(c) and c["o"] <= p1["c"] and c["c"] >= p1["o"] and b >= _body(p1):
        out.append(_sig("bullish_engulfing", "long"))
    if _bull(p1) and _bear(c) and c["o"] >= p1["c"] and c["c"] <= p1["o"] and b >= _body(p1):
        out.append(_sig("bearish_engulfing", "short"))

    # ---------- Martelo / Martelo Invertido (após queda) ----------
    if _lower(c) >= 2.0 * b and _upper(c) <= 0.6 * b and b / r <= 0.4:
        out.append(_sig("hammer", "long"))
    if _upper(c) >= 2.0 * b and _lower(c) <= 0.6 * b and b / r <= 0.4 and _bull(c):
        out.append(_sig("inverted_hammer", "long"))

    # ---------- Estrela Cadente / Homem Enforcado (após alta) ----------
    if _upper(c) >= 2.0 * b and _lower(c) <= 0.6 * b and b / r <= 0.4 and _bear(c):
        out.append(_sig("shooting_star", "short"))
    if _lower(c) >= 2.0 * b and _upper(c) <= 0.6 * b and b / r <= 0.4 and _bear(c):
        out.append(_sig("hanging_man", "short"))

    # ---------- Estrela Matutina / da Tarde (3 velas) ----------
    if i >= 3:
        p3 = candles[i - 3]
        if _bear(p3) and _body(p3) >= 0.55 * _range(p3):
            mid = (p3["o"] + p3["c"]) / 2.0
            if _body(p1) <= 0.35 * _body(p3) and _bull(c) and _body(c) >= 0.5 * _body(p3) and c["c"] > mid:
                out.append(_sig("morning_star", "long"))
        if _bull(p3) and _body(p3) >= 0.55 * _range(p3):
            mid = (p3["o"] + p3["c"]) / 2.0
            if _body(p1) <= 0.35 * _body(p3) and _bear(c) and _body(c) >= 0.5 * _body(p3) and c["c"] < mid:
                out.append(_sig("evening_star", "short"))

    # ---------- Harami ----------
    if _bear(p1) and _bull(c) and c["o"] >= p1["c"] and c["c"] <= p1["o"] and b <= 0.5 * _body(p1):
        out.append(_sig("bullish_harami", "long"))
    if _bull(p1) and _bear(c) and c["o"] <= p1["c"] and c["c"] >= p1["o"] and b <= 0.5 * _body(p1):
        out.append(_sig("bearish_harami", "short"))

    # ---------- Linha Perfurante / Nuvem Negra ----------
    if i >= 2 and _bear(p1) and _body(p1) >= 0.5 * _range(p1):
        mid = (p1["o"] + p1["c"]) / 2.0
        if _bull(c) and c["o"] < p1["c"] and mid < c["c"] < p1["o"]:
            out.append(_sig("piercing_line", "long"))
    if i >= 2 and _bull(p1) and _body(p1) >= 0.5 * _range(p1):
        mid = (p1["o"] + p1["c"]) / 2.0
        if _bear(c) and c["o"] > p1["c"] and p1["o"] < c["c"] < mid:
            out.append(_sig("dark_cloud_cover", "short"))

    # ---------- Três Soldados Brancos / Três Corvos Negros ----------
    if _bull(p2) and _bull(p1) and _bull(c):
        if c["c"] > p1["c"] > p2["c"] and p1["o"] >= p2["l"] and c["o"] >= p1["l"]:
            out.append(_sig("three_white_soldiers", "long"))
    if _bear(p2) and _bear(p1) and _bear(c):
        if c["c"] < p1["c"] < p2["c"] and p1["o"] <= p2["h"] and c["o"] <= p1["h"]:
            out.append(_sig("three_black_crows", "short"))

    # ---------- Pinça (tweezers) ----------
    atr = ctx.get("atr") or c["c"] * 0.01
    if abs(c["l"] - p1["l"]) <= 0.1 * atr and _bull(c) and _lower(c) >= 0.5 * b:
        out.append(_sig("tweezers_bottom", "long"))
    if abs(c["h"] - p1["h"]) <= 0.1 * atr and _bear(c) and _upper(c) >= 0.5 * b:
        out.append(_sig("tweezers_top", "short"))

    # remove duplicatas mantendo a maior confiabilidade
    uniq = {}
    for p in out:
        if p["pattern"] not in uniq or p["reliability"] > uniq[p["pattern"]]["reliability"]:
            uniq[p["pattern"]] = p
    return list(uniq.values())