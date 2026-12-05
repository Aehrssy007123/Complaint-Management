# VPS Deployment Guide (Docker Compose + Caddy HTTPS)

Deploy the full **Shoption AI-Powered Complaint Management Portal** (`postgres`, `redis`, `api`, `worker`, `web`, and `caddy` for automatic HTTPS) on a single Linux VPS (Ubuntu 22.04/24.04 or Debian).

## 1. Server Requirements

- **CPU / RAM:** Minimum 2 vCPU, **4 GB RAM** recommended (for local `faster-whisper` and `sentence-transformers` models inside `worker`).
- **Disk:** 20+ GB SSD.
- **Firewall:** Allow TCP ports `22` (SSH), `80` (HTTP), and `443` (HTTPS). Keep `5432` and `6379` closed (not exposed in `docker-compose.prod.yml`).
- **DNS:** Point your domain (e.g. `complaints.yourdomain.com`) `A` record to the VPS public IP before starting Caddy so Let's Encrypt can issue a TLS certificate.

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
