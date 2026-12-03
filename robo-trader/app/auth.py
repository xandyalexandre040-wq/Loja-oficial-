"""
Autorização do dono da conta.

O robô só negocia automaticamente depois que o DONO autoriza com o PIN
(configurado em OWNER_PIN). A autorização gera um token com validade
configurável (TOKEN_HOURS). Sem token válido: o robô apenas ANALISA.

Segurança: comparação em tempo constante (anti timing-attack), segredo HMAC
gerado a cada boot (tokens morrem no restart — comportamento desejado).
"""
import base64
import hashlib
import hmac
import secrets
import time


class AuthManager:
    def __init__(self, settings):
        self.pin = str(settings.owner_pin)
        self.secret = secrets.token_bytes(32)
        self.ttl_sec = max(60, int(settings.token_hours) * 3600)

    def authorize(self, pin: str):
        """Valida o PIN do dono. Retorna (ok, token_ou_None, erro)."""
        if not hmac.compare_digest(str(pin), self.pin):
            return False, None, "PIN incorreto"
        exp = int(time.time()) + self.ttl_sec
        payload = str(exp)
        sig = hmac.new(self.secret, payload.encode(), hashlib.sha256).hexdigest()
        token = base64.urlsafe_b64encode(f"{payload}.{sig}".encode()).decode()
        return True, token, None

    def valid(self, token: str) -> bool:
        if not token:
            return False
        try:
            raw = base64.urlsafe_b64decode(token.encode()).decode()
            payload, sig = raw.rsplit(".", 1)
            expect = hmac.new(self.secret, payload.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, expect):
                return False
            return int(payload) > time.time()
        except Exception:
            return False

    def expires_in(self) -> int:
        return self.ttl_sec