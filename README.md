# Hôm Nay Ăn Gì? — Family Meal Voting PWA & Data/RecSys Platform

A **mobile-first Progressive Web App (PWA)** designed for daily family meal planning—handling lunch/dinner check-ins, cook and eater role permissions, menu voting, a segmented meal wheel, and native Web Push notifications on **iOS 16.4+ and Android**.

Beyond everyday household use, the app also acts as a **live behavioral data source** for an end-to-end Data Engineering & Recommender System platform (Medallion Lakehouse, Feature Store, and Champion–Challenger modeling).

---

## Key Features (Phase 1 — Implemented)

- **Cook & Eater Role Permissions:** Clearly shows who is cooking each meal (default cook or reassigned per session). The cook can:
  - Announce the menu directly without starting a vote.
  - Browse private contextual menu suggestions before deciding.
  - Open family voting, then confirm the top-voted option or override with any dish/combo.
- **Mobile-First UX & Themes:**
  - Dedicated **Lunch** (warm terracotta) and **Dinner** (indigo/violet) themes with automatic slot defaults and dynamic `theme-color`.
  - One-tap meal check-in: **Eating**, **Late** (preset slots or custom time picker), or **Not Eating**.
  - **Segmented radial SVG meal wheel** for indecisive days, with anti-repetition weighting and direct "cook this" or "propose to vote" actions.
- **Family-Friendly Auth:** Shared 4-digit family PIN (HMAC-signed token) and one-tap member selection persisted on the device.
- **Contextual Recommendations (Champion v1):** Combines:
  - Live weather context from **Open-Meteo** (no API key required).
  - **Vietnamese Lunar & Solar calendar** (automatic Mùng 1 / Rằm vegetarian awareness and holidays).
  - Recency decay to prevent repeating dishes across recent meals.
  - Active-member vote preference centroids over **16-dimensional dish embeddings** (`pgvector` on PostgreSQL; JSON fallback on SQLite).
- **80 Pre-Seeded Vietnamese Dishes:** Organized across four categories (`man`, `canh`, `xao`, `don`) with tags, prep time, vegetarian flag, spice level, and custom family dish creation.
- **Native Web Push (VAPID) & Automated Cron:** Browser-native push notifications (with an iOS Safari *Add to Home Screen* install guide) triggered automatically by GitHub Actions at **09:30, 10:00, 15:30, and 16:00 (UTC+7)**.
- **Mobile Touch Event Tracking:** Batched ingestion of touch interactions (`app_open`, `push_click`, `checkin_submit`, `menu_impression`, `card_dwell`, `card_swipe`, `scroll_depth`, `menu_tap`, `vote_cast`, `vote_change`, `wheel_spin`, `wheel_accept`, `cook_*`) persisted to the database and buffered to **Redis Streams** (`events:mobile:raw`).

---

## Implementation Roadmap

- [x] **Phase 1 — Family App & Live Ingestion:** Monorepo, mobile-first PWA (Vite + React + TypeScript + Tailwind + Service Worker), FastAPI backend, PostgreSQL/`pgvector` schema (with SQLite local dev fallback), 80 seeded Vietnamese dishes, Open-Meteo weather, Vietnamese Lunar/Solar calendar, native Web Push (VAPID), touch event tracking to Redis Streams, and GitHub Actions cron workflows.
- [x] **Phase 2 — Local Data Engineering Stack:** Redpanda/Kafka + DLQ → MinIO (Bronze Parquet) → PySpark (Silver) → PostgreSQL DWH + dbt Core (Gold Star Schema & DQ tests) → Apache Airflow DAGs → Metabase BI queries.
- [x] **Phase 3 — RecSys & MLOps Loop:** 6–12 month `sim_benchmark` household simulator with seasonal/preference data drift, causal offline/online Feature Store, Challenger ranker (LightGBM / L2 fallback) with promotion gate (`Recall@3`, `NDCG@3`, `MRR`), PSI/override drift monitoring (optional Evidently AI), and safe version-gated Cloud Sync.

---

## Architecture & Deployment

- **Architecture Blueprint:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) *(Vietnamese)*
- **Free-Tier Cloud Deploy Guide:** [docs/DEPLOY_GUIDE.md](docs/DEPLOY_GUIDE.md) *(Vietnamese)*

The Phase 1 production architecture runs on free-tier cloud services:

| Layer | Service |
| :--- | :--- |
| **Frontend PWA** | Vercel (`apps/pwa`, Vite static build) |
| **Backend API** | Render (Docker, `render.yaml`, FastAPI + Uvicorn) |
| **Database & Vectors** | Neon or Supabase (PostgreSQL + `pgvector`) |
| **Event Stream Buffer** | Upstash Redis (Redis Streams: `events:mobile:raw`) |
| **Scheduled Push Jobs** | GitHub Actions (`.github/workflows/meal-notifications.yml`) |

---

## Repository Structure

```text
meal-voting-PWA/
├── apps/
│   ├── api/                         # FastAPI backend, RecSys Champion v1, Web Push, 80-dish seed & tests
│   └── pwa/                         # Mobile-first PWA (Vite + React + TypeScript + Tailwind + SW)
├── data-platform/                   # Phase 2: Redpanda, MinIO, PySpark Silver, dbt Gold, Airflow DAGs & Metabase SQL
├── ml/                              # Phase 3: sim_benchmark simulator, Feature Store, Challenger ranker, Drift & Cloud Sync
├── docs/
│   ├── ARCHITECTURE.md              # Full hybrid architecture blueprint
│   └── DEPLOY_GUIDE.md              # Step-by-step free-tier cloud deployment guide
├── scripts/
│   ├── generate_deploy_secrets.py   # Generates APP_SECRET_KEY, CRON_SECRET, and VAPID keypair
│   └── start-local.ps1              # Helper script to start local dev services on Windows
├── .github/workflows/
│   └── meal-notifications.yml       # Scheduled Web Push triggers (09:30, 10:00, 15:30, 16:00 VN)
├── docker-compose.dev.yml           # Local stack: Postgres (pgvector) + Redis + API + PWA
├── render.yaml                      # Render Blueprint for backend deployment
└── .env.example                     # Environment variable template
```

---

## Quick Start

### Option 1: Local Development (No Docker Required)

**1. Start the Backend (`apps/api`)**

```bash
cd apps/api
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Uses SQLite (`cooking_dev.db`) by default and automatically seeds `family_main` (4 members: Ba, Mẹ, Anh, Em + 80 Vietnamese dishes).
- Default PIN for **local development only**: `1234` (change `FAMILY_PIN` before deploying to production).
- Interactive API docs: `http://localhost:8000/docs`

**2. Start the Frontend PWA (`apps/pwa`)**

```bash
cd apps/pwa
npm install
npm run dev
```

- Open `http://localhost:5173` in a mobile viewport or phone browser on the same network.
- Enter the local dev PIN (`1234`) and pick a family member.

### Option 2: Docker Compose (with PostgreSQL `pgvector` + Redis)

```bash
cp .env.example .env
docker compose -f docker-compose.dev.yml up --build
```

---

## Testing & Build

```bash
# Backend unit & integration tests
pytest apps/api/tests -v

# Frontend TypeScript check & Vite production build
cd apps/pwa && npm run build
```

---

## Generating Production Secrets

Before deploying Phase 1 to the cloud, generate fresh secret keys and a VAPID keypair (do not commit the output):

```bash
python scripts/generate_deploy_secrets.py
```

This prints `APP_SECRET_KEY`, `CRON_SECRET`, `VAPID_PUBLIC_KEY`, and `VAPID_PRIVATE_KEY` ready for Render and GitHub Actions Secrets.
