"""
Robô Trader — servidor principal (FastAPI).

Serve:
- a API REST gerada pelo app (prefixo /api) — ver app/api/routes.py;
- o painel web (pasta static/).

Execução:
    uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .auth import AuthManager
from .config import SETTINGS
from .engine.robot import Robot
from .store import Store

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = SETTINGS
    store = Store(cfg)
    auth = AuthManager(cfg)
    store.auth = auth
    robot = Robot(cfg, store)
    app.state.cfg = cfg
    app.state.store = store
    app.state.auth = auth
    app.state.robot = robot
    store.log_event(
        "boot",
        f"servidor iniciado — dados: {cfg.data_mode} | negócio: {cfg.trading_mode} | "
        f"exchange: {cfg.exchange} | símbolo: {cfg.symbols} | TF: {cfg.timeframe}"
    )
    if cfg.auto_start:
        # AUTO_START liga o robô em modo ANÁLISE (auto-trade OFF até o dono autorizar)
        await robot.start(auto_trade=False)
    yield
    await robot.stop()
    store.save_state(robot.broker.equity)


app = FastAPI(
    title="Robô Trader — análise gráfica automatizada",
    version="1.0.0",
    description=(
        "Robô de análise de padrões gráficos para as 3 maiores exchanges "
        "(Binance, Bybit, OKX). Opera SOMENTE com autorização do dono (PIN), "
        "em modo paper/testnet — este app não movimenta dinheiro real e não "
        "possui endpoint de saque/transferência."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")