"""
Teste de fumaça: engine (dados demo -> padrões -> backtest) + API de ponta a ponta.

Rodar a partir da pasta robo-trader:
    .venv/bin/python tests/smoke_test.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DATA_DIR", "/tmp/robo-trader-test-data")
os.environ.setdefault("OWNER_PIN", "2468")


def test_engine():
    from app.config import SETTINGS
    from app.engine import backtest
    from app.engine.indicators import Indicators
    from app.engine.patterns import detect
    from app.exchanges.demo import DemoFeed

    feed = DemoFeed("BTCUSDT", "15m", seed="smoke-test", history=2500)
    candles = feed.history(2500)
    assert len(candles) == 2500
    for c in candles[:500]:
        assert c["h"] >= max(c["o"], c["c"]) - 1e-9, "high inconsistente"
        assert c["l"] <= min(c["o"], c["c"]) + 1e-9, "low inconsistente"
        assert c["v"] > 0, "volume inválido"

    ind = Indicators(candles)
    total = 0
    for i in range(ind.WARMUP, len(candles)):
        total += len(detect(candles, i, ind.ctx(i)))
    assert total > 50, f"poucos padrões detectados: {total}"

    results = backtest.run_all(candles, SETTINGS, 10000, split=0.2)
    assert len(results) == 6, "esperava 5 estratégias + ensemble"
    ens = results[-1]
    assert ens["trades"] > 0, "ensemble não gerou trades nos dados demo"
    for r in results:
        assert "win_rate" in r and "profit_factor" in r and "max_drawdown_pct" in r
        if r["out_of_sample"]:
            assert "win_rate" in r["out_of_sample"]
    print(f"  engine OK: {total} padrões detectados; ensemble com {ens['trades']} trades, "
          f"wr={ens['win_rate']}%, PF={ens['profit_factor']}, retorno={ens['total_return_pct']}%")


def test_api():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as client:
        assert client.get("/api/health").json()["ok"] is True
        st = client.get("/api/status").json()
        assert st["data_mode"] == "demo" and st["trading_mode"] == "paper"
        assert st["exchange"] == "binance"

        # páginas estáticas
        r = client.get("/")
        assert r.status_code == 200 and "Robô Trader" in r.text
        assert client.get("/app.js").status_code == 200
        assert client.get("/styles.css").status_code == 200
        assert client.get("/vendor/lightweight-charts.standalone.production.js").status_code == 200

        # autorização do dono
        assert client.post("/api/auth/authorize", json={"pin": "errado"}).status_code == 401
        tok = client.post("/api/auth/authorize", json={"pin": "2468"}).json()["token"]
        assert tok

        # escrita sem token deve falhar
        assert client.post("/api/robot/start", json={"auto_trade": False}).status_code == 401

        # ligar robô (análise apenas)
        r = client.post("/api/robot/start", json={"token": tok, "auto_trade": False})
        assert r.status_code == 200, r.text
        assert r.json()["status"]["robot_running"] is True

        # candles
        r = client.get("/api/market/candles?symbol=BTCUSDT&timeframe=15m&limit=250")
        assert r.status_code == 200 and len(r.json()["candles"]) > 100

        # estratégias + confiabilidade
        info = client.get("/api/strategies").json()
        assert len(info["strategies"]) == 5
        assert len(info["pattern_reliability"]) >= 14
        assert "aviso" in info

        # backtest via API
        t0 = time.time()
        bt = client.post("/api/backtest", json={"symbol": "BTCUSDT", "timeframe": "15m", "split": 0.2})
        assert bt.status_code == 200, bt.text
        data = bt.json()
        assert len(data["results"]) == 6 and data["candles"] > 1000
        print(f"  backtest via API OK em {time.time() - t0:.1f}s ({data['candles']} velas)")

        # leituras gerais
        for path in ("/api/signals", "/api/positions", "/api/trades", "/api/equity", "/api/events", "/api/config"):
            assert client.get(path).status_code == 200, path

        # config exige token
        assert client.post("/api/config", json={"risk_per_trade": 0.02}).status_code == 401
        assert client.post("/api/config", json={"token": tok, "risk_per_trade": 0.01}).status_code == 200
        assert client.post("/api/config", json={"token": tok, "risk_per_trade": 0.9}).status_code == 400

        # kill switch (sem token — ação protetiva)
        assert client.post("/api/robot/kill").status_code == 200
        assert client.get("/api/status").json()["killed"] is True

    print("  api OK")


if __name__ == "__main__":
    print("== teste engine ==")
    test_engine()
    print("== teste api ==")
    test_api()
    print("SMOKE TEST OK")