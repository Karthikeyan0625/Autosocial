<<<<<<< HEAD
# AutoSocial AI 🤖📱

> AI-powered social media automation platform — generate captions, schedule posts, and analyse performance across Instagram, Facebook, and LinkedIn from a single dashboard.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Tech Stack](#tech-stack)
3. [Project Folder Structure](#project-folder-structure)
4. [Prerequisites](#prerequisites)
5. [Environment Variables](#environment-variables)
6. [Local Setup Guide](#local-setup-guide)
   - [MySQL Setup](#mysql-setup)
   - [FastAPI Setup](#fastapi-setup)
   - [n8n Setup](#n8n-setup)
   - [Frontend Setup](#frontend-setup)
7. [Docker Setup (Recommended)](#docker-setup-recommended)
8. [Production Deployment Guide](#production-deployment-guide)
9. [API Reference](#api-reference)
10. [n8n Workflows](#n8n-workflows)
11. [Troubleshooting](#troubleshooting)

---

## Project Overview

AutoSocial AI lets you:

- **Upload images** → AI analyses them via n8n + GPT-4 Vision
- **Generate captions** automatically for Instagram / Facebook / LinkedIn
- **Schedule and publish** posts across all three platforms
- **Track analytics** — reach, engagement, impressions per post and platform
- **Receive SMS/email notifications** on post success or failure
- **Retry failed posts** automatically via n8n retry-handler workflow

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | HTML5, Vanilla JS, CSS3 |
| Backend API | Python 3.11, FastAPI, Uvicorn |
| Database | MySQL 8.0, SQLAlchemy ORM |
| Cache / Queue | Redis 7 |
| Automation | n8n (self-hosted) |
| AI / LLM | OpenAI GPT-4 Vision |
| Social APIs | Instagram Graph API, Facebook Graph API, LinkedIn API |
| SMS | Twilio |
| Containerisation | Docker, Docker Compose |
| Reverse Proxy | Nginx |

---

## Project Folder Structure

```
autosocial-ai/
│
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── README.md
│
├── frontend/
│   ├── index.html            # Landing page
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html        # Main post composer & scheduler
│   ├── history.html          # Post history & status
│   ├── analytics.html        # Charts & metrics
│   ├── settings.html         # Account & social connections
│   ├── app.js                # Shared JS logic
│   └── main.css              # Global styles
│
├── backend/
│   ├── main.py               # FastAPI app entry point, CORS, lifespan
│   ├── config.py             # Pydantic Settings (reads .env)
│   ├── database.py           # SQLAlchemy engine + session factory
│   ├── models.py             # ORM table models
│   ├── schemas.py            # Pydantic request/response schemas
│   ├── security.py           # JWT creation/verification, password hashing
│   ├── dependencies.py       # FastAPI dependency injectors
│   ├── utils.py              # Shared helpers (logging, pagination, etc.)
│   ├── requirements.txt      # Python dependencies
│   │
│   ├── routers/
│   │   ├── auth.py           # /auth — register, login, refresh, logout
│   │   ├── posts.py          # /posts — CRUD, upload, schedule, publish
│   │   ├── analytics.py      # /analytics — metrics endpoints
│   │   └── social_accounts.py# /social — connect/disconnect platforms
│   │
│   └── services/
│       ├── ai_service.py           # OpenAI GPT-4 Vision integration
│       ├── notification_service.py # Twilio SMS + email
│       ├── scheduler_service.py    # APScheduler job management
│       ├── analytics_service.py    # Aggregation logic
│       ├── instagram_service.py    # Instagram Graph API
│       ├── facebook_service.py     # Facebook Graph API
│       └── linkedin_service.py     # LinkedIn API v2
│
├── database/
│   ├── schema.sql            # Full DDL — tables, indexes, constraints
│   └── seed.sql              # Demo/test data
│
├── n8n/
│   └── workflows/
│       ├── image-analysis.json     # Webhook → GPT-4 Vision → return caption
│       ├── caption-generation.json # Trigger → AI caption variants → store
│       ├── social-posting.json     # Schedule trigger → multi-platform post
│       ├── sms-notification.json   # Post result → Twilio SMS
│       └── retry-handler.json      # Failed post → exponential back-off retry
│
└── config/
    ├── mysql/
    │   └── my.cnf            # MySQL tuning (InnoDB buffer, slow query log)
    └── nginx/
        ├── nginx.conf        # Worker settings, gzip, security headers
        └── conf.d/
            └── autosocial.conf  # Server block, proxy_pass rules
```

---

## Prerequisites

| Tool | Minimum Version | Notes |
|------|----------------|-------|
| Python | 3.11 | pyenv recommended |
| MySQL | 8.0 | or use Docker service |
| Redis | 7.x | or use Docker service |
| Node.js | 18 LTS | required by n8n (local) |
| n8n | latest | local or Docker |
| Docker | 24+ | for containerised setup |
| Docker Compose | 2.20+ | bundled with Docker Desktop |

---

## Environment Variables

Copy `.env.example` to `.env` and fill in every value before starting.

```bash
cp .env.example .env
```

### `.env.example`

```dotenv
# ── Application ─────────────────────────────────────────────
APP_NAME=AutoSocial AI
APP_ENV=development            # development | production
APP_SECRET_KEY=CHANGE_ME_to_a_64_char_random_string
DEBUG=true
ALLOWED_ORIGINS=http://localhost,http://localhost:80

# ── JWT ─────────────────────────────────────────────────────
JWT_SECRET_KEY=CHANGE_ME_another_64_char_secret
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# ── MySQL ────────────────────────────────────────────────────
MYSQL_ROOT_PASSWORD=root_secret
MYSQL_DATABASE=autosocial
MYSQL_USER=autosocial
MYSQL_PASSWORD=db_secret
DATABASE_URL=mysql+pymysql://autosocial:db_secret@localhost:3306/autosocial

# ── Redis ────────────────────────────────────────────────────
REDIS_PASSWORD=redis_secret
REDIS_URL=redis://:redis_secret@localhost:6379/0

# ── OpenAI ──────────────────────────────────────────────────
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o

# ── Instagram Graph API ──────────────────────────────────────
INSTAGRAM_APP_ID=
INSTAGRAM_APP_SECRET=
INSTAGRAM_REDIRECT_URI=http://localhost:8000/social/instagram/callback

# ── Facebook Graph API ───────────────────────────────────────
FACEBOOK_APP_ID=
FACEBOOK_APP_SECRET=
FACEBOOK_REDIRECT_URI=http://localhost:8000/social/facebook/callback

# ── LinkedIn API ─────────────────────────────────────────────
LINKEDIN_CLIENT_ID=
LINKEDIN_CLIENT_SECRET=
LINKEDIN_REDIRECT_URI=http://localhost:8000/social/linkedin/callback

# ── Twilio SMS ───────────────────────────────────────────────
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_PHONE_NUMBER=+1XXXXXXXXXX

# ── n8n ─────────────────────────────────────────────────────
N8N_HOST=localhost
N8N_PROTOCOL=http
N8N_WEBHOOK_URL=http://localhost:5678
N8N_BASIC_AUTH_USER=admin
N8N_BASIC_AUTH_PASSWORD=n8n_secret
N8N_ENCRYPTION_KEY=CHANGE_ME_32_char_key
N8N_DB_NAME=autosocial_n8n

# ── Timezone ─────────────────────────────────────────────────
TZ=Asia/Kolkata
```

> **Security**: Never commit `.env` to version control. Add it to `.gitignore`.

---

## Local Setup Guide

### MySQL Setup

#### Option A — Docker (fastest)

```bash
docker run -d \
  --name autosocial_mysql \
  -e MYSQL_ROOT_PASSWORD=root_secret \
  -e MYSQL_DATABASE=autosocial \
  -e MYSQL_USER=autosocial \
  -e MYSQL_PASSWORD=db_secret \
  -p 3306:3306 \
  mysql:8.0
```

Wait ~20 s for MySQL to initialise, then load the schema:

```bash
mysql -h 127.0.0.1 -P 3306 -u autosocial -pdb_secret autosocial \
  < database/schema.sql

mysql -h 127.0.0.1 -P 3306 -u autosocial -pdb_secret autosocial \
  < database/seed.sql
```

#### Option B — Native MySQL (macOS / Linux)

```bash
# macOS
brew install mysql@8.0
brew services start mysql@8.0

# Ubuntu / Debian
sudo apt install mysql-server
sudo systemctl start mysql

# Create database and user
mysql -u root -p <<'SQL'
CREATE DATABASE IF NOT EXISTS autosocial CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'autosocial'@'localhost' IDENTIFIED BY 'db_secret';
GRANT ALL PRIVILEGES ON autosocial.* TO 'autosocial'@'localhost';
FLUSH PRIVILEGES;
SQL

mysql -u autosocial -pdb_secret autosocial < database/schema.sql
mysql -u autosocial -pdb_secret autosocial < database/seed.sql
```

---

### FastAPI Setup

```bash
# 1. Clone the repository
git clone https://github.com/your-org/autosocial-ai.git
cd autosocial-ai

# 2. Create and activate virtual environment
python3.11 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install --upgrade pip
pip install -r backend/requirements.txt

# 4. Copy and configure environment
cp .env.example .env
# Edit .env with your values

# 5. Run database migrations / verify schema
python -c "from backend.database import engine; print('DB connected:', engine.url)"

# 6. Start the development server
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

# API docs available at:
#   http://localhost:8000/docs      (Swagger UI)
#   http://localhost:8000/redoc     (ReDoc)
#   http://localhost:8000/health    (Health check)
```

**`backend/requirements.txt` (reference)**

```
fastapi==0.111.*
uvicorn[standard]==0.30.*
uvloop==0.19.*
sqlalchemy==2.0.*
pymysql==1.1.*
cryptography==42.*
alembic==1.13.*
pydantic==2.7.*
pydantic-settings==2.3.*
python-jose[cryptography]==3.3.*
passlib[bcrypt]==1.7.*
python-multipart==0.0.*
httpx==0.27.*
openai==1.30.*
apscheduler==3.10.*
redis==5.0.*
twilio==9.1.*
python-dotenv==1.0.*
Pillow==10.3.*
```

---

### n8n Setup

#### Option A — Docker (recommended)

n8n is included in `docker-compose.yml` and starts automatically. Access it at `http://localhost:5678`.

#### Option B — Native (npm)

```bash
# Install n8n globally
npm install -g n8n

# Set environment variables (or export from .env)
export N8N_BASIC_AUTH_ACTIVE=true
export N8N_BASIC_AUTH_USER=admin
export N8N_BASIC_AUTH_PASSWORD=n8n_secret
export N8N_ENCRYPTION_KEY=CHANGE_ME_32_char_key
export WEBHOOK_URL=http://localhost:5678
export GENERIC_TIMEZONE=Asia/Kolkata

# Start n8n
n8n start
# Dashboard: http://localhost:5678
```

#### Import Workflows

After n8n is running:

1. Log in at `http://localhost:5678`
2. Go to **Workflows → Import from File**
3. Import each file from `n8n/workflows/`:
   - `image-analysis.json`
   - `caption-generation.json`
   - `social-posting.json`
   - `sms-notification.json`
   - `retry-handler.json`
4. Open each workflow, update credential nodes with your API keys, and **Activate** it.
5. Copy the webhook URLs generated by n8n and add them to your `.env`:
   ```
   N8N_IMAGE_ANALYSIS_WEBHOOK=http://localhost:5678/webhook/image-analysis
   N8N_CAPTION_WEBHOOK=http://localhost:5678/webhook/caption-generation
   N8N_POSTING_WEBHOOK=http://localhost:5678/webhook/social-posting
   ```

---

### Frontend Setup

The frontend is static HTML/CSS/JS — no build step required.

**Development (Python static server)**:

```bash
cd frontend
python3 -m http.server 3000
# Open http://localhost:3000
```

**Production**: Nginx serves `/frontend` directly (configured in `config/nginx/conf.d/autosocial.conf`).

---

## Docker Setup (Recommended)

The fastest way to run the full stack locally.

```bash
# 1. Clone repo
git clone https://github.com/your-org/autosocial-ai.git
cd autosocial-ai

# 2. Configure environment
cp .env.example .env
# Fill in API keys, secrets, passwords

# 3. Build and start all services
docker compose up --build -d

# 4. View logs
docker compose logs -f app
docker compose logs -f n8n

# 5. Check service health
docker compose ps

# 6. Stop all services
docker compose down

# 7. Stop and remove volumes (full reset)
docker compose down -v
```

**Service URLs after startup:**

| Service | URL |
|---------|-----|
| Frontend + API | http://localhost |
| FastAPI Docs | http://localhost/api/docs |
| n8n Dashboard | http://localhost:5678 |
| MySQL | localhost:3306 (internal only) |
| Redis | localhost:6379 (internal only) |

---

## Production Deployment Guide

### 1. Server Requirements

- **VPS / Cloud**: 2 vCPU, 4 GB RAM minimum (DigitalOcean, AWS EC2, Hetzner)
- **OS**: Ubuntu 22.04 LTS
- **Domain**: Point your domain's A record to the server IP

### 2. Server Initial Setup

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Docker
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker

# Install Docker Compose plugin
sudo apt install docker-compose-plugin -y

# Verify
docker --version
docker compose version
```

### 3. Deploy Application

```bash
# Clone on server
git clone https://github.com/your-org/autosocial-ai.git /opt/autosocial
cd /opt/autosocial

# Configure production environment
cp .env.example .env
nano .env
# Set APP_ENV=production, DEBUG=false
# Use strong random secrets (openssl rand -hex 32)
# Set real API keys and domain names
```

### 4. SSL with Let's Encrypt (Certbot)

```bash
sudo apt install certbot python3-certbot-nginx -y

# Obtain certificate (replace with your domain)
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com

# Certbot auto-renews; verify with:
sudo certbot renew --dry-run
```

Update `config/nginx/conf.d/autosocial.conf` to reference the cert paths:

```nginx
ssl_certificate     /etc/letsencrypt/live/yourdomain.com/fullchain.pem;
ssl_certificate_key /etc/letsencrypt/live/yourdomain.com/privkey.pem;
```

Mount the cert directory in `docker-compose.yml`:

```yaml
nginx:
  volumes:
    - /etc/letsencrypt:/etc/letsencrypt:ro
```

### 5. Production Environment Checklist

```bash
# Required .env changes for production:
APP_ENV=production
DEBUG=false
APP_SECRET_KEY=<openssl rand -hex 32>
JWT_SECRET_KEY=<openssl rand -hex 32>
N8N_ENCRYPTION_KEY=<openssl rand -hex 16>
ALLOWED_ORIGINS=https://yourdomain.com

# Use strong DB/Redis passwords
MYSQL_PASSWORD=<openssl rand -base64 24>
REDIS_PASSWORD=<openssl rand -base64 24>
```

### 6. Start Production Stack

```bash
cd /opt/autosocial
docker compose up -d --build

# Verify all services healthy
docker compose ps

# Monitor logs
docker compose logs -f --tail=100
```

### 7. Systemd Service (auto-restart on reboot)

```bash
sudo tee /etc/systemd/system/autosocial.service > /dev/null <<EOF
[Unit]
Description=AutoSocial AI Docker Compose Stack
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/autosocial
ExecStart=/usr/bin/docker compose up -d --build
ExecStop=/usr/bin/docker compose down
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable autosocial
sudo systemctl start autosocial
```

### 8. Database Backups

```bash
# Create backup script
cat > /opt/autosocial/scripts/backup.sh <<'EOF'
#!/bin/bash
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR=/opt/autosocial/backups
mkdir -p $BACKUP_DIR

docker exec autosocial_mysql mysqldump \
  -u autosocial -p"${MYSQL_PASSWORD}" autosocial \
  | gzip > "$BACKUP_DIR/autosocial_$TIMESTAMP.sql.gz"

# Keep last 14 days
find $BACKUP_DIR -name "*.sql.gz" -mtime +14 -delete
echo "Backup completed: autosocial_$TIMESTAMP.sql.gz"
EOF

chmod +x /opt/autosocial/scripts/backup.sh

# Schedule daily at 2 AM
(crontab -l 2>/dev/null; echo "0 2 * * * /opt/autosocial/scripts/backup.sh >> /var/log/autosocial-backup.log 2>&1") | crontab -
```

### 9. Monitoring

```bash
# Real-time container stats
docker stats

# Application health
curl https://yourdomain.com/health

# n8n workflow execution history
# → http://yourdomain.com:5678 → Executions
```

---

## API Reference

Base URL: `http://localhost:8000` (dev) | `https://yourdomain.com/api` (prod)

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/register` | Register new user |
| POST | `/auth/login` | Login, receive JWT |
| POST | `/auth/refresh` | Refresh access token |
| GET | `/posts` | List posts (paginated) |
| POST | `/posts` | Create & schedule post |
| GET | `/posts/{id}` | Get post details |
| DELETE | `/posts/{id}` | Delete post |
| POST | `/posts/{id}/publish` | Immediately publish |
| GET | `/analytics/summary` | Overall metrics |
| GET | `/analytics/posts` | Per-post analytics |
| GET | `/social/accounts` | List connected accounts |
| POST | `/social/instagram/connect` | Connect Instagram |
| POST | `/social/facebook/connect` | Connect Facebook |
| POST | `/social/linkedin/connect` | Connect LinkedIn |
| GET | `/health` | Health check |

Full interactive docs: `http://localhost:8000/docs`

---

## n8n Workflows

| Workflow | Trigger | Description |
|----------|---------|-------------|
| `image-analysis` | Webhook POST | Accepts image, calls GPT-4 Vision, returns analysis |
| `caption-generation` | Webhook POST | Takes analysis + platform, returns AI captions |
| `social-posting` | Schedule / Webhook | Publishes to Instagram, Facebook, LinkedIn |
| `sms-notification` | Called by social-posting | Sends Twilio SMS on post success/failure |
| `retry-handler` | Error trigger | Retries failed posts with exponential back-off (max 3×) |

---

## Troubleshooting

### MySQL connection refused

```bash
# Check container is healthy
docker compose ps mysql
# If unhealthy, view logs:
docker compose logs mysql
```

### n8n workflows not triggering

- Ensure workflows are **Activated** (toggle in n8n UI)
- Confirm `WEBHOOK_URL` in `.env` matches the actual reachable URL
- Check n8n logs: `docker compose logs n8n`

### JWT token errors (401)

- Verify `JWT_SECRET_KEY` is identical in `.env` and inside the running container
- Check token expiry: `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`

### Social API errors

- Instagram / Facebook tokens expire every 60 days — reconnect via Settings
- LinkedIn tokens expire every 60 days — reconnect via Settings
- Ensure redirect URIs in your app dashboards exactly match `.env` values

### Port conflicts

```bash
# Find process using port 3306
sudo lsof -i :3306
# Change port mapping in docker-compose.yml if needed
```

---

## License

MIT © 2025 AutoSocial AI. See [LICENSE](LICENSE) for details.
=======
# autosocial-ai

