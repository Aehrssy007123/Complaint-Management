# Free & Simple Deployment Guide (Docker Compose + Caddy)

Deploy the full **Shoption AI-Powered Complaint Management Portal** (`postgres`, `redis`, `api`, `worker`, `web`, and `caddy`) for **$0**.

> **Why not Render/Fly 512 MB free tiers?** The `worker` runs local `faster-whisper` + `sentence-transformers` (PyTorch), which needs **2–4 GB RAM**. Use either a free **Cloudflare Tunnel** on your PC or **Oracle Cloud Always Free VM** (24 GB RAM, $0/month).

## Option A: Instant Free Public URL from Your PC (Simplest)

1. Open **Docker Desktop** and start the local stack:
   ```powershell
   docker compose up -d --wait
   ```
2. Install [Cloudflare `cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) and expose Caddy/the app with one command (no account or domain required):
   ```powershell
   cloudflared tunnel --url http://localhost:3000
   ```
   *(If sharing outside your PC, set `NEXT_PUBLIC_API_URL=/api/v1` and run `docker compose -f docker-compose.prod.yml up -d --build --wait` with `DOMAIN=:80`, then tunnel `http://localhost:80` so both Web and `/api/v1` share the same HTTPS tunnel URL.)*

## Option B: Always-On $0 Cloud VPS (Oracle Cloud Always Free)

1. Create an **Oracle Cloud Always Free** Ampere A1 Ubuntu VM (up to 4 OCPUs, 24 GB RAM, $0/month).
2. Open ingress ports `80` and `443` in the VM's security list/firewall.
3. No custom domain? Use `<YOUR_VPS_IP>.sslip.io` as `DOMAIN` for automatic free HTTPS via Caddy.

## Option C: Frontend on Vercel + Backend Hosted Separately

1. Import the repo on **Vercel** and set **Root Directory** to `apps/web`.
2. Set these Vercel environment variables:
   - `NEXT_PUBLIC_API_URL=/api/v1`
   - `API_PROXY_TARGET=https://<your-backend-host>` (proxies `/api/v1/*` via [next.config.mjs](../../apps/web/next.config.mjs) so auth cookies stay same-origin).
3. On your backend (`api` + `worker` + `postgres` + `redis` hosted on a VPS or Docker Space), set `WEB_BASE_URL=https://<your-app>.vercel.app` and `COOKIE_SECURE=true`.

## 2. Clone & Configure `.env`

```bash
git clone <your-repo-url> shoption-complaints
cd shoption-complaints
cp .env.example .env
```

Generate fresh secrets (never reuse dev keys or leave `GENERATE_ME` / `replace-me` / `change_me` — the API refuses to start outside `APP_ENV=local` if placeholders remain):

```bash
python3 - <<'EOF'
import base64, secrets
print("POSTGRES_PASSWORD=" + secrets.token_hex(24))
print("JWT_SECRET=" + secrets.token_hex(32))
print("ADMIN_SEED_PASSWORD=" + secrets.token_urlsafe(18))
print("AUDIO_ENCRYPTION_KEY=" + base64.b64encode(secrets.token_bytes(32)).decode())
EOF
```

Generate `DATA_ENCRYPTION_KEYS` using Docker or Python `cryptography`:

```bash
docker run --rm python:3.11-slim sh -c "pip install -q cryptography && python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
```

Set these production values in `.env`:

```dotenv
APP_ENV=production
DOMAIN=complaints.yourdomain.com
API_BASE_URL=https://complaints.yourdomain.com
WEB_BASE_URL=https://complaints.yourdomain.com
NEXT_PUBLIC_API_URL=https://complaints.yourdomain.com/api/v1
COOKIE_SECURE=true

# Match POSTGRES_PASSWORD and use host "postgres" inside Docker
DATABASE_URL=postgresql+psycopg://shoption:<POSTGRES_PASSWORD>@postgres:5432/complaints
REDIS_URL=redis://redis:6379/0

# Select a real LLM provider (LLM_PROVIDER=mock is blocked in production)
LLM_PROVIDER=gemini
LLM_MODEL=gemini-2.5-flash
GEMINI_API_KEY=<your-real-key>
```

## 3. Build, Start & Initialize

```bash
# Build and start all 6 containers
docker compose -f docker-compose.prod.yml up -d --build --wait

# Run database migrations
docker compose -f docker-compose.prod.yml run --rm api alembic upgrade head

# Create initial admin account
docker compose -f docker-compose.prod.yml run --rm api python scripts/seed_admin.py

# Verify LLM connectivity
docker compose -f docker-compose.prod.yml run --rm api python scripts/check_llm.py
```

## 4. Verify & Maintain

- **Status:** `docker compose -f docker-compose.prod.yml ps`
- **Logs:** `docker compose -f docker-compose.prod.yml logs -f api worker caddy`
- **Public Upload:** `https://complaints.yourdomain.com/`
- **Admin Dashboard:** `https://complaints.yourdomain.com/login`
- **API Health:** `curl https://complaints.yourdomain.com/api/v1/health`
