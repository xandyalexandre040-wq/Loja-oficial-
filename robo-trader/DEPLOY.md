# ☁️ Guia de deploy GRÁTIS — Robô Trader

Objetivo: colocar o robô no ar com um link público permanente, **sem pagar nada**.
São 3 opções, da mais fácil para a mais robusta. Todas uses as MESMAS variáveis do `.env.example`.

> 🔒 Regras de ouro (valem para qualquer opção):
> - Defina um `OWNER_PIN` seu (nunca deixe o padrão `2468`);
> - Mantenha `TRADING_MODE=paper` (ou `testnet`). O app **não tem** endpoint de saque — dinheiro real nunca é movimentado;
> - Dados reais (candles públicos, sem chave): `DATA_MODE=live`.

---

## Opção 1 — Render (mais fácil, ~5 min, plano free)

Já deixamos um `render.yaml` na **raiz do repositório** (Blueprint pronto):

1. Crie conta em [render.com](https://render.com) → botão **sign in with GitHub** (grátis);
2. **New → Blueprint** → selecione o repositório `Loja-oficial-`;
3. O Render lê o `render.yaml` e mostra o serviço `robo-trader` — ele vai pedir o valor de `OWNER_PIN`: **digite um PIN seu**;
4. **Apply / Deploy** → aguarde o build (~3–6 min, o app é leve);
5. Pronto: sua URL será algo como `https://robo-trader.onrender.com` — abra, autorize com seu PIN e ligue o robô.

**Particularidades do plano free (honestidade):**
- O serviço **dorme após ~15 min sem acesso**. O primeiro acesso depois disso leva ~50 s ("cold start") — depois responde normal;
- Para manter acordado de graça: crie uma conta free em [cron-job.org](https://cron-job.org) e agende um **GET** na sua URL + `/api/health` a cada 10 minutos;
- Para 24/7 de verdade sem sleep: use a Opção 3 (ou plano pago ~US$ 7/mês do Render).

---

## Opção 2 — Railway (interface ainda mais simples, créditos de trial)

1. [railway.app](https://railway.app) → login com GitHub;
2. **New Project → Deploy from GitHub repo** → `Loja-oficial-`;
3. Nas configurações do serviço: **Root Directory = `robo-trader`** (o Dockerfile será detectado);
4. Aba **Variables**: adicione `OWNER_PIN` (seu PIN), e opcionalmente `DATA_MODE=live`, `SYMBOLS`, `TIMEFRAME`;
5. **Settings → Networking → Generate Domain** → URL pública na hora.

Obs.: o Railway hoje funciona com créditos de trial (não há free tier eterno) — depois esgota ou você assina. Para testar sem custo imediato, é ótimo.

---

## Opção 3 — Oracle Cloud "Always Free" (VPS 24/7 grátis de verdade)

A Oracle oferece até 4 OCPUs ARM + 24 GB RAM **grátis para sempre** (pede cartão só para verificação de identidade, sem cobrança).

1. [oracle.com/cloud/free](https://www.oracle.com/cloud/free/) → **Start for free** → crie conta;
2. Crie uma VM (shape: **VM.Standard.A1.Flex**, Ubuntu 22.04/24.04) e anote o IP público;
3. Conecte via SSH e instale Docker:

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
git clone https://github.com/SEU-USUARIO/Loja-oficial-.git
cd Loja-oficial-/robo-trader
OWNER_PIN=SEU_PIN DATA_MODE=live SYMBOLS=BTCUSDT docker compose up -d --build
```

4. Abra `http://IP-DA-VM:8000` (e, se quiser HTTPS, coloque um Caddy/Nginx na frente — o README principal tem mais detalhes);
5. Para iniciar no boot do servidor: `sudo docker compose up -d` já usa `restart: unless-stopped` no compose — basta ativar o docker no boot (`sudo systemctl enable docker`).

Outras alternativas free com cartão de verificação: **Google Cloud** (VM e2-micro always-free) e **Fly.io** (crédito inicial + cartão).

---

## ✅ Checklist pós-deploy (qualquer opção)

- [ ] Abrir a URL e ver o painel carregar (gráfico + robô analisando);
- [ ] `GET /api/health` responde `{"ok":true}` (adicione `/api/health` no fim da URL);
- [ ] **🔑 Autorizar dono** com SEU PIN → **▶ Iniciar robô**;
- [ ] Marcar "permitir auto-trade" só quando quiser negociação simulada automática;
- [ ] Conferir a aba **🧪 Backtest** com `DATA_MODE=live` para medir a assertividade real;
- [ ] Testar o **🛑 KILL** e o reinício (deve religar sem problemas);
- [ ] Trocar o `OWNER_PIN` se alguém souber o padrão.

## Problemas comuns

| Sintoma | Causa/solução |
|---|---|
| Build falha no Render | Confira se o `rootDir: robo-trader` do `render.yaml` está íntegro e o Dockerfile foi commitado |
| App sobe mas não abre | Verifique se a porta usa `${PORT:-8000}` (o Dockerfile já está corrigido) |
| Cold start lento (Render free) | Normal após 15 min dormindo — use o ping do cron-job.org |
| Erro 401 ao iniciar robô | Token expirado ou PIN errado — autorize de novo com o PIN definido |
| Robô não negocia | Auto-trade OFF (marque a caixa antes de iniciar) ou KILL ativo (use ▶ Iniciar novamente) |