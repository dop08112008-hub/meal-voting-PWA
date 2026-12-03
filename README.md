# Hôm Nay Ăn Gì? — Family Meal Planner & Data/RecSys Platform

Ứng dụng **Mobile-first PWA** giúp gia đình điểm danh bữa ăn (Trưa / Tối), bình chọn thực đơn, quay vòng quay chọn món, và nhận thông báo Web Push tự động (iOS & Android) — đồng thời đóng vai trò **nguồn dữ liệu sống** cho hệ thống Data Engineering & Recommender System (Medallion Lakehouse, Feature Store, Champion–Challenger).

Xem chi tiết kiến trúc tại [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Trạng thái Triển khai

- [x] **Phase 1:** Monorepo, Mobile-first PWA (Vite + React + TS + Tailwind + Service Worker), FastAPI Backend, Schema Postgres/`pgvector` (tương thích SQLite local dev), Seed 80 món cơm nhà Việt, Thời tiết Open-Meteo, Lịch Âm/Dương VN, Native Web Push (VAPID), Mobile Touch Event Tracking → Redis Streams, GitHub Actions Cron.
- [ ] **Phase 2:** Local DE Stack (Redpanda/Kafka + DLQ → MinIO Bronze → PySpark Silver → dbt Gold Star Schema → Airflow → Metabase).
- [ ] **Phase 3:** Simulator 6–12 tháng + Data Drift, Feature Store, Challenger (LightGBM), Evidently AI, Shadow/Canary Rollout & Cloud Sync.

---

## Cấu trúc Thư mục

```text
cooking/
├── docs/ARCHITECTURE.md        # Bản thiết kế kiến trúc tổng thể
├── apps/
│   ├── api/                    # FastAPI Backend + RecSys Champion v1 + Web Push + Seed 80 món
│   └── pwa/                    # Mobile-first PWA (Vite + React + TypeScript + Tailwind)
├── .github/workflows/          # Cron gửi thông báo bữa ăn (9:30, 10:00, 15:30, 16:00 VN)
├── docker-compose.dev.yml      # Postgres (pgvector) + Redis + API + PWA cho local dev
└── .env.example                # Mẫu biến môi trường Cloud & Local
```

---

## Chạy Local Nhanh (Không cần cài Docker)

### 1. Chạy Backend (`apps/api`)
```powershell
cd c:\cooking\apps\api
C:\Users\Admin\AppData\Local\Python\bin\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
- Mặc định dùng SQLite (`cooking_dev.db`) và tự động seed `family_main` (4 thành viên: Ba, Mẹ, Anh, Em + 80 món Việt + mã PIN mặc định `1234`).
- Swagger API Docs: `http://localhost:8000/docs`

### 2. Chạy Frontend PWA (`apps/pwa`)
```powershell
cd c:\cooking\apps\pwa
npm install
npm run dev
```
- Mở trình duyệt mobile view tại `http://localhost:5173`.
- Nhập PIN mặc định: `1234`.

### 3. Hoặc chạy bằng Docker Compose (kèm Postgres `pgvector` + Redis)
```powershell
copy .env.example .env
docker compose -f docker-compose.dev.yml up --build
```

---

## Chạy Kiểm thử (Tests & Build)

```powershell
# Backend pytest
c:\cooking\apps\api\.venv\Scripts\pytest.exe c:\cooking\apps\api\tests -v

# Frontend TypeScript + Vite production build
cd c:\cooking\apps\pwa && npm run build
```
