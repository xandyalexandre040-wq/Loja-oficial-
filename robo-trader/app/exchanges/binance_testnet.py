"""
Ordens na Binance TESTNET (testnet.binance.vision) — dinheiro 100% FICTÍCIO.

Este é o ÚNICO módulo do app que envia ordens a uma exchange, e somente quando
o dono configura TRADING_MODE=testnet + chaves de TESTNET. A testnet não tem
dinheiro real: é impossível movimentar fundos reais por aqui.

Segurança recomendada (mesmo na testnet, como boa prática):
- chave usada SOMENTE para trading spot (nunca habilitar saques);
- whitelist de IP do servidor;
- nunca versionar chaves (use variáveis de ambiente).

AVISO: este módulo não pôde ser testado no ambiente de desenvolvimento
(sem acesso à testnet a partir daqui). Valide com poucas ordens antes de
confiar. O modo padrão (paper) não depende deste módulo.
"""
import hashlib
import hmac
import time
from urllib.parse import urlencode

import httpx


class BinanceTestnetBroker:
    BASE = "https://testnet.binance.vision"

    def __init__(self, api_key: str, api_secret: str):
        if not api_key or not api_secret:
            raise ValueError("chaves da testnet ausentes")
        self.key = api_key
        self.secret = api_secret.encode()

    def _signed(self, method: str, path: str, params: dict) -> dict:
        params = dict(params)
        params["recvWindow"] = 5000
        params["timestamp"] = int(time.time() * 1000)
        query = urlencode(params)
        sig = hmac.new(self.secret, query.encode(), hashlib.sha256).hexdigest()
        url = f"{self.BASE}{path}?{query}&signature={sig}"
        r = httpx.request(method, url, headers={"X-MBX-APIKEY": self.key}, timeout=12)
        data = r.json()
        if r.status_code >= 400:
            raise RuntimeError(f"testnet {r.status_code}: {data}")
        return data

    def market_order(self, symbol: str, side: str, quantity: float) -> dict:
        """side: BUY | SELL — mercado à vista na testnet (dinheiro fictício)."""
        return self._signed("POST", "/api/v3/order", {
            "symbol": symbol.upper(),
            "side": side.upper(),
            "type": "MARKET",
            "quantity": f"{quantity:.6f}",
        })

    def account_info(self) -> dict:
        return self._signed("GET", "/api/v3/account", {})