/* ===== Robô Trader — painel (vanilla JS + lightweight-charts) ===== */
"use strict";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

let TOKEN = localStorage.getItem("robot_token") || "";
let STATUS = null;
let mainChart = null, candleSeries = null, volSeries = null, emaFast = null, emaSlow = null;
let equityChart = null, equitySeries = null;
let chartLastTime = 0;
let chartSymbol = "", chartTimeframe = "";
let strategiesCache = null;

/* ---------------- helpers ---------------- */

function fmtPrice(p) {
  if (p == null || isNaN(p)) return "—";
  if (p >= 1000) return p.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
  if (p >= 1) return p.toLocaleString("pt-BR", { maximumFractionDigits: 3 });
  return p.toLocaleString("pt-BR", { maximumFractionDigits: 6 });
}
function fmtMoney(v, withSign) {
  if (v == null || isNaN(v)) return "—";
  const s = v >= 0 && withSign ? "+" : "";
  return s + v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " USDT";
}
function fmtPct(v) { return v == null ? "—" : (v >= 0 ? "+" : "") + v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + "%"; }
function fmtTime(ms) {
  if (!ms) return "—";
  return new Date(ms).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}
function cls(v) { return v > 0 ? "pos" : v < 0 ? "neg" : "neu"; }

function toast(msg, isError) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (isError ? " error" : "");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), 4200);
}

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
  if (TOKEN) headers["X-Owner-Token"] = TOKEN;
  if (opts.body && opts.body.token !== undefined && TOKEN) opts.body.token = TOKEN;
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401) {
    TOKEN = ""; localStorage.removeItem("robot_token");
    updateAuthUI();
    throw new Error("Autorização necessária — informe o PIN do dono.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || ("erro " + res.status));
  return data;
}

/* ---------------- abas ---------------- */

$$(".tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".tab").forEach((b) => b.classList.remove("active"));
    $$(".tab-section").forEach((s) => s.classList.remove("active"));
    btn.classList.add("active");
    $("#tab-" + btn.dataset.tab).classList.add("active");
    if (btn.dataset.tab === "negociacoes") loadEquityChart(true);
    if (btn.dataset.tab === "estrategias") loadStrategies();
    if (mainChart) setTimeout(() => mainChart.applyOptions({ width: $("#chart-main").clientWidth }), 30);
    if (equityChart) setTimeout(() => equityChart.applyOptions({ width: $("#chart-equity").clientWidth }), 30);
  });
});

/* ---------------- autorização (PIN) ---------------- */

function updateAuthUI() {
  const ok = !!TOKEN;
  $("#auth-state").textContent = ok ? "dono autorizado ✓" : "não autorizado";
  $("#auth-state").className = "auth-state" + (ok ? " ok" : "");
  $("#btn-start").disabled = !ok;
  $("#btn-stop").disabled = !(ok && STATUS && STATUS.robot_running);
}

$("#btn-auth").addEventListener("click", () => {
  $("#pin-error").textContent = "";
  $("#pin-input").value = "";
  $("#pin-modal").classList.remove("hidden");
  $("#pin-input").focus();
});
$("#btn-pin-cancel").addEventListener("click", () => $("#pin-modal").classList.add("hidden"));
$("#btn-pin-ok").addEventListener("click", doAuthorize);
$("#pin-input").addEventListener("keydown", (e) => { if (e.key === "Enter") doAuthorize(); });

async function doAuthorize() {
  const pin = $("#pin-input").value.trim();
  if (!pin) return;
  try {
    const res = await api("/api/auth/authorize", { method: "POST", body: JSON.stringify({ pin }) });
    TOKEN = res.token;
    localStorage.setItem("robot_token", TOKEN);
    $("#pin-modal").classList.add("hidden");
    updateAuthUI();
    toast("Dono autorizado! Token válido por " + Math.round(res.expires_in_sec / 3600) + "h.");
  } catch (e) {
    $("#pin-error").textContent = e.message;
  }
}

/* ---------------- controles do robô ---------------- */

$("#btn-start").addEventListener("click", async () => {
  if (!TOKEN) { $("#pin-modal").classList.remove("hidden"); return; }
  const auto = $("#chk-auto").checked;
  try {
    await api("/api/robot/start", { method: "POST", body: JSON.stringify({ auto_trade: auto }) });
    toast(auto ? "Robô iniciado com AUTO-TRADE (paper/testnet — dinheiro fictício)." : "Robô iniciado em modo análise (auto-trade OFF).");
    refreshStatus();
  } catch (e) { toast(e.message, true); }
});

$("#btn-stop").addEventListener("click", async () => {
  try { await api("/api/robot/stop", { method: "POST", body: JSON.stringify({}) }); toast("Robô parado."); refreshStatus(); }
  catch (e) { toast(e.message, true); }
});

$("#btn-kill").addEventListener("click", async () => {
  try { await api("/api/robot/kill", { method: "POST", body: "{}" }); toast("KILL SWITCH acionado — robô desligado e negociação bloqueada.", true); refreshStatus(); }
  catch (e) { toast(e.message, true); }
});

/* ---------------- status ---------------- */

async function refreshStatus() {
  try {
    STATUS = await api("/api/status");
  } catch (e) { return; }
  const s = STATUS;
  $("#hdr-equity").textContent = fmtMoney(s.equity);
  $("#badge-exchange").textContent = (s.data_mode === "live" ? s.exchange : "demo") + " · " + s.symbols.join(",");
  $("#badge-mode").textContent = "dados: " + s.data_mode.toUpperCase() + " · negócio: " + s.trading_mode.toUpperCase();
  const badge = $("#badge-status");
  if (s.killed) { badge.className = "badge status-off"; badge.innerHTML = '<span class="dot"></span> KILL'; badge.style.color = "var(--red)"; }
  else if (s.robot_running && s.auto_trade) { badge.className = "badge status-auto"; badge.innerHTML = '<span class="dot"></span> auto-trade ON'; }
  else if (s.robot_running) { badge.className = "badge status-on"; badge.innerHTML = '<span class="dot"></span> analisando'; }
  else { badge.className = "badge status-off"; badge.innerHTML = '<span class="dot"></span> parado'; badge.style.color = ""; }

  $("#card-equity").textContent = fmtMoney(s.equity);
  $("#card-upnl").textContent = fmtMoney(s.unrealized, true);
  $("#card-upnl").className = cls(s.unrealized);
  $("#card-daily").textContent = fmtMoney(s.daily_pnl, true);
  $("#card-daily").className = cls(s.daily_pnl);
  $("#card-daily-limit").textContent = "limite diário: -" + fmtMoney(s.daily_loss_limit).replace(" USDT", "");
  $("#card-positions").textContent = s.open_positions;
  $("#card-bars").textContent = "velas processadas: " + s.bars_processed;
  $("#card-trades").textContent = s.trades_total;
  $("#card-winrate").textContent = s.win_rate == null ? "—" : fmtPct(s.win_rate);
  if (s.last_error) console.warn("robô:", s.last_error);
  updateAuthUI();
}

/* ---------------- gráfico principal ---------------- */

function ema(values, period) {
  const out = new Array(values.length).fill(null);
  if (values.length < period) return out;
  const k = 2 / (period + 1);
  let prev = values.slice(0, period).reduce((a, b) => a + b, 0) / period;
  out[period - 1] = prev;
  for (let i = period; i < values.length; i++) { prev = values[i] * k + prev * (1 - k); out[i] = prev; }
  return out;
}

function initChart(width) {
  if (mainChart || typeof LightweightCharts === "undefined") return;
  mainChart = LightweightCharts.createChart($("#chart-main"), {
    width: width || $("#chart-main").clientWidth,
    height: 420,
    layout: { background: { type: "solid", color: "#111827" }, textColor: "#9ca3af" },
    grid: { vertLines: { color: "#1a2334" }, horzLines: { color: "#1a2334" } },
    rightPriceScale: { borderColor: "#1f2937" },
    timeScale: { timeVisible: true, secondsVisible: false, borderColor: "#1f2937" },
  });
  candleSeries = mainChart.addCandlestickSeries({
    upColor: "#22c55e", downColor: "#ef4444",
    borderUpColor: "#22c55e", borderDownColor: "#ef4444",
    wickUpColor: "#22c55e", wickDownColor: "#ef4444",
  });
  volSeries = mainChart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol" });
  volSeries.priceScale().applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });
  emaFast = mainChart.addLineSeries({ color: "#60a5fa", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
  emaSlow = mainChart.addLineSeries({ color: "#f59e0b", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
  window.addEventListener("resize", () => {
    if (mainChart) mainChart.applyOptions({ width: $("#chart-main").clientWidth });
    if (equityChart) equityChart.applyOptions({ width: $("#chart-equity").clientWidth });
  });
}

async function loadChart(full) {
  if (!STATUS) return;
  const symbol = STATUS.symbols[0];
  const tf = STATUS.timeframe;
  if (!mainChart) initChart();
  if (!mainChart) return;
  if (!full && symbol === chartSymbol && tf === chartTimeframe && chartLastTime) {
    // atualização incremental: busca só as velas novas
    try {
      const data = await api(`/api/market/candles?symbol=${symbol}&timeframe=${tf}&limit=3`);
      const closes = data.candles.map((c) => c.c);
      for (const c of data.candles) {
        if (c.t > chartLastTime) {
          candleSeries.update({ time: c.t / 1000, open: c.o, high: c.h, low: c.l, close: c.c });
          volSeries.update({ time: c.t / 1000, value: c.v, color: c.c >= c.o ? "rgba(34,197,94,.45)" : "rgba(239,68,68,.45)" });
          chartLastTime = c.t;
        }
      }
      // EMAs: recorta as duas últimas com a série mantida em memória
      if (data.candles.length) {
        const last = data.candles[data.candles.length - 1];
        $("#chart-title").textContent = `Gráfico — ${symbol} ${tf} · candles + EMA20/EMA50 + volume`;
        $("#chart-src").textContent = "fonte: " + (STATUS.data_mode === "live" ? STATUS.exchange.toUpperCase() + " (real)" : "demo simulado") + " · preço: " + fmtPrice(last.c);
        $("#card-price") && ($("#card-price").textContent = "preço: " + fmtPrice(last.c));
      }
    } catch (e) { /* offline — tenta de novo no próximo poll */ }
    return;
  }
  // carga completa
  chartSymbol = symbol; chartTimeframe = tf;
  try {
    const data = await api(`/api/market/candles?symbol=${symbol}&timeframe=${tf}&limit=400`);
    const candles = data.candles;
    if (!candles.length) return;
    const closes = candles.map((c) => c.c);
    const e20 = ema(closes, 20), e50 = ema(closes, 50);
    candleSeries.setData(candles.map((c) => ({ time: c.t / 1000, open: c.o, high: c.h, low: c.l, close: c.c })));
    volSeries.setData(candles.map((c) => ({ time: c.t / 1000, value: c.v, color: c.c >= c.o ? "rgba(34,197,94,.45)" : "rgba(239,68,68,.45)" })));
    emaFast.setData(candles.map((c, i) => e20[i] != null ? { time: c.t / 1000, value: e20[i] } : null).filter(Boolean));
    emaSlow.setData(candles.map((c, i) => e50[i] != null ? { time: c.t / 1000, value: e50[i] } : null).filter(Boolean));
    chartLastTime = candles[candles.length - 1].t;
    mainChart.timeScale().fitContent();
    $("#chart-title").textContent = `Gráfico — ${symbol} ${tf} · candles + EMA20/EMA50 + volume`;
    $("#chart-src").textContent = "fonte: " + (STATUS.data_mode === "live" ? STATUS.exchange.toUpperCase() + " (real)" : "demo simulado") + " · preço: " + fmtPrice(closes[closes.length - 1]);
    await applyTradeMarkers();
  } catch (e) { console.warn("chart:", e.message); }
}

async function applyTradeMarkers() {
  try {
    const data = await api("/api/trades?limit=200");
    const markers = [];
    for (const t of data.trades) {
      if (t.t_open) markers.push({ time: Math.floor(t.t_open / 1000), position: t.side === "long" ? "belowBar" : "aboveBar", color: "#3b82f6", shape: t.side === "long" ? "arrowUp" : "arrowDown", text: "E" });
      if (t.t_close) markers.push({ time: Math.floor(t.t_close / 1000), position: t.pnl >= 0 ? "aboveBar" : "belowBar", color: t.pnl >= 0 ? "#22c55e" : "#ef4444", shape: "square", text: "X" });
    }
    markers.sort((a, b) => a.time - b.time);
    candleSeries.setMarkers(markers.slice(-120));
  } catch (e) { /* sem markers */ }
}

/* ---------------- gráfico de patrimônio ---------------- */

async function loadEquityChart(force) {
  try {
    const data = await api("/api/equity");
    const curve = data.curve;
    if (!curve.length) return;
    if (!equityChart && typeof LightweightCharts !== "undefined") {
      equityChart = LightweightCharts.createChart($("#chart-equity"), {
        height: 260,
        layout: { background: { type: "solid", color: "#111827" }, textColor: "#9ca3af" },
        grid: { vertLines: { color: "#1a2334" }, horzLines: { color: "#1a2334" } },
        rightPriceScale: { borderColor: "#1f2937" },
        timeScale: { timeVisible: true, borderColor: "#1f2937" },
      });
      equitySeries = equityChart.addLineSeries({ color: "#22c55e", lineWidth: 2, priceLineVisible: false });
    }
    if (!equitySeries) return;
    equitySeries.setData(curve.map((p) => ({ time: Math.floor(p.t / 1000), value: p.equity })));
    if (force !== false) equityChart.timeScale().fitContent();
  } catch (e) { /* ignora */ }
}

/* ---------------- tabelas ---------------- */

async function loadPositions() {
  try {
    const data = await api("/api/positions");
    const tb = $("#tbl-positions");
    if (!data.positions.length) { tb.innerHTML = '<tr><td colspan="9" class="empty">nenhuma posição aberta</td></tr>'; return; }
    tb.innerHTML = data.positions.map((p) => `
      <tr>
        <td><strong>${p.symbol}</strong></td>
        <td>${p.side === "long" ? "🟢 compra" : "🔴 venda"}</td>
        <td>${p.qty.toLocaleString("pt-BR", { maximumFractionDigits: 6 })}</td>
        <td>${fmtPrice(p.entry)}</td>
        <td>${fmtPrice(p.current_price)}</td>
        <td>${fmtPrice(p.stop)}</td>
        <td>${fmtPrice(p.target)}</td>
        <td class="${cls(p.unrealized_pnl)}">${fmtMoney(p.unrealized_pnl, true)}${p.unrealized_pnl_pct != null ? " (" + fmtPct(p.unrealized_pnl_pct) + ")" : ""}</td>
        <td title="${p.reason || ""}">${p.strategy_name || p.strategy}${p.nome_pt ? " · " + p.nome_pt : ""}</td>
      </tr>`).join("");
  } catch (e) { /* ignora */ }
}

async function loadTrades() {
  try {
    const data = await api("/api/trades?limit=60");
    $("#trades-count").textContent = data.total + " trades no total";
    const tb = $("#tbl-trades");
    if (!data.trades.length) { tb.innerHTML = '<tr><td colspan="12" class="empty">nenhum trade fechado ainda</td></tr>'; return; }
    tb.innerHTML = data.trades.map((t) => `
      <tr>
        <td>${fmtTime(t.t_open)}</td>
        <td>${fmtTime(t.t_close)}</td>
        <td><strong>${t.symbol}</strong></td>
        <td>${t.side === "long" ? "compra" : "venda"}</td>
        <td>${t.qty.toLocaleString("pt-BR", { maximumFractionDigits: 6 })}</td>
        <td>${fmtPrice(t.entry)}</td>
        <td>${fmtPrice(t.exit)}</td>
        <td class="${cls(t.pnl)}">${fmtMoney(t.pnl, true)}</td>
        <td class="${cls(t.pnl_pct)}">${fmtPct(t.pnl_pct)}</td>
        <td>${t.reason || ""}</td>
        <td>${t.strategy_name || t.strategy || ""}</td>
        <td>${t.nome_pt || t.pattern || ""}</td>
      </tr>`).join("");
  } catch (e) { /* ignora */ }
}

async function loadSignals() {
  try {
    const data = await api("/api/signals?limit=60");
    const tb = $("#tbl-signals");
    if (!data.signals.length) { tb.innerHTML = '<tr><td colspan="12" class="empty">aguardando o robô processar velas…</td></tr>'; return; }
    tb.innerHTML = data.signals.map((s) => `
      <tr>
        <td>${(s.ts || "").replace("T", " ").replace("+00:00", "")}</td>
        <td><strong>${s.symbol}</strong></td>
        <td>${s.strategy_name || s.strategy}</td>
        <td>${s.nome_pt || s.pattern || "—"}</td>
        <td>${s.side === "long" ? "🟢" : "🔴"}</td>
        <td><strong>${s.score}</strong></td>
        <td>${s.reliability != null ? Math.round(s.reliability * 100) + "%" : "—"}</td>
        <td>${fmtPrice(s.entry)}</td>
        <td>${fmtPrice(s.stop)}</td>
        <td>${fmtPrice(s.target)}</td>
        <td><span class="action-badge action-${s.action}">${s.action}</span></td>
        <td title="${s.reason || ""}" style="max-width:340px;overflow:hidden;text-overflow:ellipsis">${s.decision || ""}${s.reason ? " — " + s.reason : ""}</td>
      </tr>`).join("");
  } catch (e) { /* ignora */ }
}

async function loadEvents() {
  try {
    const data = await api("/api/events?limit=40");
    $("#log-events").innerHTML = data.events.map((e) => `
      <div class="log-item ${e.level === "error" ? "error" : e.kind === "trade" ? "trade" : e.kind === "KILL" ? "KILL" : ""}">
        <span class="ts">${(e.ts || "").replace("T", " ").slice(5, 19)}</span><strong>[${e.kind}]</strong> ${e.msg}
      </div>`).join("");
  } catch (e) { /* ignora */ }
}

/* ---------------- estratégias ---------------- */

async function loadStrategies() {
  if (strategiesCache) { renderStrategies(strategiesCache); return; }
  try {
    strategiesCache = await api("/api/strategies");
    renderStrategies(strategiesCache);
  } catch (e) { /* ignora */ }
}

function renderStrategies(info) {
  $("#strat-cards").innerHTML = info.strategies.map((s, i) => `
    <div class="strat-card">
      <h3>${i + 1}. ${s.nome}</h3>
      <span class="tipo">${s.tipo}</span>
      <p>${s.desc}</p>
      <div class="fonte">📚 ${s.fonte}</div>
    </div>`).join("");
  $("#pat-source").textContent = info.reliability_source;
  const rel = Object.entries(info.pattern_reliability).sort((a, b) => b[1] - a[1]);
  const ptMap = {};
  // descrições vêm do backend? não — mapeamento local pequeno:
  const nomes = {
    morning_star: ["Estrela Matutina", "long"], evening_star: ["Estrela da Tarde", "short"],
    bearish_engulfing: ["Engolfo de Baixa", "short"], bullish_engulfing: ["Engolfo de Alta", "long"],
    hammer: ["Martelo", "long"], shooting_star: ["Estrela Cadente", "short"],
    three_black_crows: ["Três Corvos Negros", "short"], piercing_line: ["Linha Perfurante", "long"],
    dark_cloud_cover: ["Nuvem Negra", "short"], bullish_harami: ["Harami de Alta", "long"],
    bearish_harami: ["Harami de Baixa", "short"], inverted_hammer: ["Martelo Invertido", "long"],
    tweezers_bottom: ["Pinça de Baixa", "long"], tweezers_top: ["Pinça de Alta", "short"],
    three_white_soldiers: ["Três Soldados Brancos", "long"], hanging_man: ["Homem Enforcado", "short"],
  };
  $("#tbl-patterns").innerHTML = rel.map(([k, v]) => {
    const [nome, lado] = nomes[k] || [k, "—"];
    const pct = Math.round(v * 100);
    const w = Math.max(6, pct - 40);
    const barCls = pct >= 65 ? "" : pct >= 55 ? "mid" : "low";
    return `<tr><td><strong>${nome}</strong> <span class="hint">(${k})</span></td><td class="hint">${lado === "long" ? "reversão/continuação de ALTA" : "reversão/continuação de BAIXA"}</td><td>${lado === "long" ? "🟢" : "🔴"}</td>
      <td><div class="bar-wrap"><div class="bar-fill ${barCls}" style="width:${Math.min(100, w + 30)}%"></div></div> <strong>${pct}%</strong></td></tr>`;
  }).join("");
}

/* ---------------- backtest ---------------- */

$("#btn-bt").addEventListener("click", async () => {
  const btn = $("#btn-bt");
  btn.disabled = true; btn.textContent = "⏳ Rodando…";
  try {
    const split = (parseFloat($("#bt-split").value) || 20) / 100;
    const body = { symbol: $("#bt-symbol").value.trim().toUpperCase(), timeframe: $("#bt-tf").value, split };
    const data = await api("/api/backtest", { method: "POST", body: JSON.stringify(body) });
    renderBacktest(data);
    toast("Backtest concluído (" + data.candles + " velas).");
  } catch (e) { toast(e.message, true); }
  finally { btn.disabled = false; btn.textContent = "🧪 Rodar backtest"; }
});

function renderBacktest(data) {
  $("#bt-meta").innerHTML = `Símbolo <strong>${data.symbol}</strong> · TF <strong>${data.timeframe}</strong> · ${data.candles} velas · custos: fee ${(data.costs.fee_rate * 100).toFixed(2)}% + slippage ${(data.costs.slippage * 100).toFixed(2)}% · out-of-sample: ${Math.round(data.split_out_of_sample * 100)}% final.<br>${data.aviso}`;
  const rows = data.results.map((r) => {
    const wr = r.win_rate;
    const wrBar = wr == null ? "—" : `<div class="bar-wrap"><div class="bar-fill ${wr >= 60 ? "" : wr >= 45 ? "mid" : "low"}" style="width:${wr}%"></div></div> <strong>${wr}%</strong>`;
    const oos = r.out_of_sample ? `n=${r.out_of_sample.trades} · wr=${r.out_of_sample.win_rate == null ? "—" : r.out_of_sample.win_rate + "%"}` : "—";
    return `<tr${r.strategy === "ensemble_robo" ? ' style="background:#13233b"' : ""}>
      <td><strong>${r.nome}</strong><br><span class="hint">${r.tipo}</span></td>
      <td>${r.trades}</td>
      <td>${wrBar}</td>
      <td>${r.profit_factor == null ? "—" : r.profit_factor}</td>
      <td class="${cls(r.expectancy_pct)}">${r.expectancy_pct == null ? "—" : fmtPct(r.expectancy_pct)}</td>
      <td class="${cls(r.total_return_pct)}">${fmtPct(r.total_return_pct)}</td>
      <td class="neg">${r.max_drawdown_pct == null ? "—" : "-" + r.max_drawdown_pct + "%"}</td>
      <td>${r.scratches || 0}</td>
      <td class="hint">${oos}</td>
    </tr>`;
  }).join("");
  $("#bt-out").innerHTML = `
    <div class="tbl-wrap" style="margin-top:12px">
      <table class="tbl">
        <thead><tr><th>Estratégia</th><th>Trades</th><th>Assertividade (win rate)</th><th>Profit Factor</th><th>Expectancy/trade</th><th>Retorno total</th><th>Drawdown máx</th><th>Saídas breakeven</th><th>Out-of-sample</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
    <p class="hint" style="margin-top:10px">⚠️ Assertividade de 80%+ não é sustentável de forma garantida — desconfie de quem prometer.
      Compare <strong>expectancy</strong> e <strong>profit factor</strong>, não só o win rate: um sistema com 45% de acerto e alvo 2R lucra;
      um com 75% de acerto e prejuízo triplo nas perdas, não. A linha destacada (ROBÔ) é a combinação que o robô opera de fato.</p>`;
}

/* ---------------- configuração ---------------- */

async function loadConfig() {
  try {
    const c = await api("/api/config");
    $("#cfg-risk").value = (c.risk_per_trade * 100).toFixed(1);
    $("#cfg-score").value = c.min_confluence_score;
    $("#cfg-tp").value = c.take_profit_r;
    $("#cfg-maxpos").value = c.max_open_trades;
    $("#cfg-symbol").value = c.symbols.join(",");
    $("#cfg-tf").value = c.timeframe;
    if ($("#bt-symbol").value === "" ) $("#bt-symbol").value = c.symbols[0];
    $("#bt-tf").value = c.timeframe;
  } catch (e) { /* ignora */ }
}

$("#cfg-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  if (!TOKEN) { $("#pin-modal").classList.remove("hidden"); return; }
  const body = {
    risk_per_trade: parseFloat($("#cfg-risk").value) / 100,
    min_confluence_score: parseFloat($("#cfg-score").value),
    take_profit_r: parseFloat($("#cfg-tp").value),
    max_open_trades: parseInt($("#cfg-maxpos").value, 10),
    symbol: $("#cfg-symbol").value.trim().toUpperCase(),
    timeframe: $("#cfg-tf").value,
  };
  try {
    const res = await api("/api/config", { method: "POST", body: JSON.stringify(body) });
    const tfChanged = res.changed.some((c) => c.startsWith("timeframe") || c.startsWith("símbolo"));
    toast(res.changed.length ? "Configuração salva: " + res.changed.join("; ") : "Nenhuma alteração.");
    if (tfChanged) { chartLastTime = 0; loadChart(true); }
  } catch (e) { toast(e.message, true); }
});

/* ---------------- loop principal ---------------- */

async function refreshAll() {
  const activeTab = ($(".tab.active") || {}).dataset?.tab || "painel";
  await refreshStatus();
  await loadChart(false);
  await loadPositions();
  await loadEvents();
  if (activeTab === "sinais") await loadSignals();
  if (activeTab === "negociacoes") await loadEquityChart(false);
}

(async function init() {
  updateAuthUI();
  await refreshStatus();
  loadConfig();
  loadStrategies();
  await loadChart(true);
  await loadPositions();
  await loadSignals();
  await loadEvents();
  await loadEquityChart(true);
  setInterval(refreshAll, 5000);
})();