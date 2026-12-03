# 🤖 Robô Trader — análise gráfica automatizada

Robô de **análise de padrões gráficos** que opera **em nuvem 24/7**, com autorização do dono da conta,
controlado por uma **API REST gerada pelo próprio app**. Conecta-se como fonte de dados às **3 maiores
exchanges do planeta** (Binance, Bybit, OKX) e negocia **somente em modo simulado** (paper/testnet).

> ## ⚠️ Sobre os "80% de assertividade" — leia isto primeiro
> Pesquisei na internet (Bulkowski/*Encyclopedia of Candlestick Charts*, Larry Connors,
> QuantifiedStrategies, ChartSnipe, TradingSim, TitanFX e estudo out-of-sample de cripto de 2026
> com 10+ pares e 6 anos de dados) antes de escrever uma linha de código. Conclusão honesta:
>
> - Os **melhores padrões documentados** revertem **59–79%** das vezes em testes históricos
>   (Estrela Matutina 78%, Engolfo de Baixa 79%, Estrela da Tarde 72%, Engolfo de Alta 63% com
>   confirmação, Martelo 60% com confirmação — Bulkowski). **Isso é taxa de reversão do padrão,
>   não lucro garantido.**
> - A estratégia **Connors RSI(2)+SMA200** mediu **~73% de acerto** no SPY 2000–2024 (81% em bull
>   markets), com ganhos médios pequenos — profit factor ~1,65.
> - Padrões **sem confirmação** (volume + suporte + vela de follow-through) falham **>60%** das
>   vezes; **com confirmação**, a taxa de erro cai para ~30%.
> - Um estudo de 2026 testou 13 estratégias famosas em cripto com divisão out-of-sample e custos:
>   **todas falharam** ou foram marginais — e win rate alto não salvou estratégias com expectancy
>   negativa (ex.: Bollinger reversion 49% de acerto, mas prejuízo após custos).
>
> **Nenhuma estratégia garante 80%+ de forma sustentável.** Quem prometer isso está mentindo.
> Este app implementa as melhores estratégias da pesquisa **com os filtros que a pesquisa recomenda**
> (confirmação, confluência, gestão de risco) e traz um **backtester honesto** (custos + out-of-sample)
> para você **medir** a assertividade real — em vez de prometer um número mágico.

---

## ✅ O que o app faz

| Recurso | Detalhe |
|---|---|
| 📊 5 estratégias de padrões gráficos | Reversão com confluência, Connors RSI(2), Bollinger+RSI, Tendência+Pullback, Divergência MACD |
| 🕯️ 16 padrões candlestick detectados | Engolfo, martelo, estrelas, harami, corvos/soldados, pinças… com confiabilidade histórica |
| 🗳️ Voto de confluência | O robô só opera quando o score atinge o mínimo; estratégias concordando na mesma vela reforçam o sinal |
| 🤖 Operação automática em nuvem | Laço asyncio processa cada vela fechada e decide abrir/gerenciar posições |
| 🔑 Autorização do dono | PIN → token com validade; sem autorização o robô **só analisa** |
| 🛡️ Gestão de risco | 1% por trade (configurável), stop por ATR/estrutura, alvo 2R, breakeven em 1R, trailing, máx. 3 posições, limite de perda diária 5% → kill switch |
| 🧪 Backtest honesto | Fees + slippage, sem lookahead, divisão in-sample/out-of-sample, métricas: win rate, PF, expectancy, drawdown |
| 🔌 API REST gerada pelo app | 16 endpoints — documentados na aba "API" do painel e abaixo |
| ☁️ 3 exchanges (dados reais) | Binance, Bybit e OKX via APIs públicas (sem chave para dados de mercado) |
| 🚫 Zero movimentação de dinheiro | Modos paper/testnet apenas. **Não existe endpoint de saque/transferência no código.** |

## 🏗️ Arquitetura

```
robo-trader/
├── app/
│   ├── main.py               # servidor FastAPI (API + painel)
│   ├── config.py             # variáveis de ambiente
│   ├── auth.py               # autorização do dono (PIN → token HMAC)
│   ├── store.py              # estado persistido (sinais, trades, equity)
│   ├── api/routes.py         # endpoints REST
│   ├── engine/
│   │   ├── indicators.py     # EMA/SMA/RSI/MACD/Bollinger/ATR/ADX/swings
│   │   ├── patterns.py       # 16 padrões candlestick + confiabilidade histórica
│   │   ├── strategies.py     # 5 estratégias + voto de confluência
│   │   ├── execution.py      # sizing, stops, saídas (backtest E robô usam a mesma)
│   │   ├── backtest.py       # métricas + out-of-sample
│   │   ├── broker.py         # corretora paper (+ teste opcional na Binance Testnet)
│   │   └── robot.py          # laço do robô em nuvem
│   └── exchanges/
│       ├── demo.py           # gerador de mercado simulado (padrão, offline)
│       ├── binance.py        # candles públicos Binance
│       ├── bybit.py          # candles públicos Bybit
│       ├── okx.py            # candles públicos OKX
│       └── binance_testnet.py# ordens na testnet (dinheiro fictício, opcional)
├── static/                   # painel web (dashboard em PT-BR)
├── tests/smoke_test.py       # teste de ponta a ponta
├── Dockerfile / docker-compose.yml / run.sh / .env.example
```

**Regra de ouro do engine:** o backtest e o robô ao vivo usam exatamente o mesmo código de execução
(`execution.py`) — a assertividade medida no backtest é a mesma lógica que o robô opera.

## 🚀 Como rodar

### Local (padrão: mercado demo simulado, dinheiro fictício)
```bash
cd robo-trader
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
# abra http://localhost:8000 — PIN padrão do dono: 2468
```
Ou simplesmente: `./run.sh`

### Testes
```bash
.venv/bin/python tests/smoke_test.py
```

### Nuvem 24/7
**Docker (recomendado):**
```bash
cd robo-trader
OWNER_PIN=9999 docker compose up -d --build
# painel em http://seu-servidor:8000
```
**Render / Railway / Fly.io:** deploy do diretório `robo-trader` (Dockerfile pronto), porta 8000,
defina `OWNER_PIN` e as demais variáveis do `.env.example` no painel do provedor.

**VPS:** `./run.sh` atrás de um proxy reverso com HTTPS (Caddy/Nginx).

## 🌐 Modos de operação

| Variável | Valores | Significado |
|---|---|---|
| `DATA_MODE` | `demo` (padrão) / `live` | `demo`: mercado simulado offline. `live`: candles **reais** das exchanges (APIs públicas, **sem chave**) |
| `EXCHANGE` | `binance` / `bybit` / `okx` | exchange dos dados no modo live |
| `TRADING_MODE` | `paper` (padrão) / `testnet` | `paper`: simulação interna. `testnet`: ordens MARKET na **Binance Testnet** (dinheiro fictício) |
| `SYMBOLS` | ex. `BTCUSDT,ETHUSDT` | símbolos monitorados |
| `TIMEFRAME` | `1m 5m 15m 1h 4h 1d` | vela de trabalho |

Exemplo com dados reais + negociação 100% simulada (risco zero):
```bash
DATA_MODE=live EXCHANGE=binance SYMBOLS=BTCUSDT,ETHUSDT TIMEFRAME=15m TRADING_MODE=paper ./run.sh
```

> As 3 maiores exchanges por volume (CoinGecko/Wu Blockchain 2025): **Binance** (~39% do spot),
> **Bybit** (~8%) e **OKX/Coinbase** no top-3 (OKX lidera derivados). O app traz adaptadores de
> dados para Binance, Bybit e OKX; Coinbase é easy-add (mesma interface).

## 🔑 Autorização e segurança

1. O robô só inicia com o painel/API. **Auto-trade exige o PIN do dono** (`OWNER_PIN`, padrão `2468` —
   **troque em produção**). Sem PIN: modo análise apenas.
2. O PIN gera um **token HMAC com validade** (`TOKEN_HOURS`, padrão 12h). Toda escrita na API exige token.
3. **Kill switch** (`POST /api/robot/kill` ou botão 🛑): interrompe tudo imediatamente — funciona até sem token.
4. **Limite de perda diária** (`DAILY_LOSS_LIMIT`, padrão 5%): atingido, o robô se desliga sozinho e registra o motivo.
5. **Esta API não movimenta dinheiro.** Não existe endpoint de saque/transferência — não há como
   pedir por aqui. Negociação apenas em `paper` (fictício) ou `testnet` (fictício da exchange).
   Se um dia você conectar ordens reais por conta própria, use chaves **somente com "spot trading"**,
   **saques DESABILITADOS** e **whitelist de IP**.
6. Proteja o painel em nuvem com HTTPS e não exponha a API abertamente sem um proxy adicional.

## 🔌 API gerada pelo app (resumo)

| Método | Endpoint | Auth | Descrição |
|---|---|---|---|
| GET | `/api/health` | — | status do servidor |
| GET | `/api/status` | — | estado completo (equity, modo, auto-trade, kill…) |
| POST | `/api/auth/authorize` | PIN | `{"pin":"…"}` → token do dono |
| POST | `/api/robot/start` | token | `{"token":"…","auto_trade":true\|false}` |
| POST | `/api/robot/stop` | token | para o robô |
| POST | `/api/robot/kill` | — | emergência (sem token, ação protetiva) |
| GET | `/api/market/candles` | — | `?symbol=&timeframe=&limit=` |
| GET | `/api/signals` · `/api/positions` · `/api/trades` · `/api/equity` · `/api/events` | — | dados do robô |
| GET | `/api/strategies` | — | estratégias + confiabilidade dos padrões + fontes |
| POST | `/api/backtest` | — | `{"symbol","timeframe","split"}` → métricas + OOS |
| GET/POST | `/api/config` | token | risco, score mínimo, alvo, símbolo, timeframe |

Exemplos completos (curl): aba **API** do painel.

## 📈 Variáveis de ambiente (principais)

```
OWNER_PIN=2468            # PIN do dono (TROQUE!)
TOKEN_HOURS=12            # validade do token de autorização
DATA_MODE=demo            # demo | live
EXCHANGE=binance          # binance | bybit | okx
SYMBOLS=BTCUSDT           # separados por vírgula
TIMEFRAME=15m             # 1m 5m 15m 1h 4h 1d
TRADING_MODE=paper        # paper | testnet
STARTING_EQUITY=10000     # patrimônio inicial fictício (USDT)
RISK_PER_TRADE=0.01       # 1% do patrimônio arriscado por trade
MAX_OPEN_TRADES=3
DAILY_LOSS_LIMIT=0.05     # 5% de perda no dia → robô desliga
TAKE_PROFIT_R=2.0         # alvo em múltiplos de R
MIN_CONFLUENCE_SCORE=2.5  # score mínimo para o robô operar
MIN_PATTERN_RELIABILITY=0.55
ALLOW_SHORT=false         # spot: só compra por padrão
FEE_RATE=0.001            # 0,1% por lado (realista p/ taker)
SLIPPAGE=0.0005           # 0,05% de deslizamento
AUTO_START=false          # true = inicia analisando no boot (auto-trade sempre OFF até autorizar)
DEMO_CANDLE_SEC=8         # velocidade de cada vela no modo demo
POLL_SEC=30               # intervalo de polling no modo live
BINANCE_TESTNET_KEY / BINANCE_TESTNET_SECRET   # só p/ TRADING_MODE=testnet
```

## 📚 Fontes pesquisadas (estratégias e confiabilidade)

- Thomas Bulkowski — *Encyclopedia of Candlestick Charts*: taxas de reversão por padrão.
- Larry Connors — *Short Term Trading Strategies That Work* + backtests públicos (BacktestEverything 2025): RSI(2)+SMA200 ~73% win rate no SPY 2000–2024.
- QuantifiedStrategies (2026): padrões candlestick com confirmação/follow-through; estudo doji (73% winners, PF 2,9).
- ChartSnipe / TradingSim (2026): engolfo 63% com volume+suporte; martelo 60% com confirmação vs 41% isolado; estrela matutina 65% com confirmação.
- TitanFX (2025): Bollinger+RSI dupla confirmação; band walk 60–70% em tendências fortes; squeeze ~70% de breakouts válidos.
- Estudo EdgeTools/TradingView (2026): 14,3 milhões de testes — divergência de histograma MACD foi a única família com significância estatística robusta (Bonferroni).
- Tessen/dev.to (2026): 13 estratégias famosas avaliadas out-of-sample em cripto (6 anos, 10+ pares) — win rate é uma armadilha; expectancy e custos decidem.
- CoinGecko / Wu Blockchain (2025–2026): ranking das maiores exchanges por volume.

## ⚠️ Avisos

- **Isto é uma ferramenta educacional, não é recomendação de investimento.** Trading involves risk.
- Resultado passado (inclusive nos backtests deste app) **não garante** resultado futuro.
- O modo demo usa **mercado sintético** — os números ali são ilustrativos da mecânica do robô,
  não uma previsão. Para números reais, rode o backtest com `DATA_MODE=live`.
- Opere apenas capital que você pode perder. Comece em paper/testnet e avalie com o backtester.