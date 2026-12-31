# Kiến trúc Tổng thể: Hôm Nay Ăn Gì? (Family Meal Planner + DE/RecSys Platform)

> **Mục tiêu kép:**
> 1. **Ứng dụng dùng thật 24/7 cho gia đình** trên cả **iOS và Android** (Mobile-first PWA, không mật khẩu phức tạp, nút bấm to, điểm danh Trưa/Tối, vote thực đơn, vòng quay ngẫu nhiên, Web Push nhắc bữa & chốt sổ theo quyết định người nấu).
> 2. **Nền tảng Data Engineering & Recommender Systems chuẩn CV**: Streaming ingestion, Lakehouse Medallion (Bronze/Silver/Gold), Star Schema, Data Quality, Feature Store (Redis + Parquet + pgvector), Champion–Challenger, Data Drift Monitoring & BI Analytics.

---

## 1. Tổng quan Kiến trúc Hybrid (\$0/tháng Cloud + Local DE/ML Lab)

Để cân bằng giữa **chạy thật 24/7 miễn phí cho gia đình** và **chạy đầy đủ stack Data Engineering / ML nặng (~5–6GB RAM)**, hệ thống chia làm 2 tầng kết nối bất đồng bộ:

```text
[ Điện thoại iOS / Android (PWA) ]
   │  HTTPS + Native Web Push (VAPID)
   ▼
┌─────────────────────── CLOUD FREE-TIER (24/7 - $0/mo) ───────────────────────┐
│  Vercel (Vite + React + TS + Tailwind PWA)                                   │
│      │                                                                       │
│      ▼                                           GitHub Actions Cron         │
│  Render / Koyeb (FastAPI Backend + RecSys Serving) ◄── 9:30/10:00/15:30/16:00│
│      ├──► Supabase / Neon (PostgreSQL + pgvector): App DB + Embeddings       │
│      └──► Upstash Redis: Online Feature Store + Redis Streams (Edge Buffer)  │
└───────────────────────────────────────┬──────────────────────────────────────┘
                                        │  (1) Pull raw events (Consumer Group ACK)
                                        │  (2) Push updated features, embeddings, Top-K
┌─────────────────────── LOCAL DOCKER (DE & ML LAB ~5-6GB RAM) ────────────────┐
│  [Ingestion]   Bridge (Redis Streams -> Kafka/Redpanda + Schema Check + DLQ) │
│                     └──► Consumer ghi Parquet -> MinIO (Bronze)              │
│  [Enrichment]  Open-Meteo Weather API + Lịch Âm/Dương VN (Rằm, Mùng 1, Lễ)  │
│  [Lakehouse]   MinIO (Bronze/Silver/Gold Parquet) + PySpark (Bronze->Silver) │
│  [Warehouse]   PostgreSQL Analytical DWH + dbt Core (Gold Star Schema + DQ)  │
│  [Orchestrate] Apache Airflow (DAGs: Ingest, ETL, Drift, Train, Cloud Sync)  │
│  [RecSys/ML]   Champion–Challenger + Simulator + Evidently AI + Registry     │
│  [BI Analytics] Metabase (Thói quen ăn uống, thời tiết, Online/Offline KPIs) │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Bảng phân bổ hạ tầng

| Thành phần | Môi trường Cloud (24/7) | Môi trường Local Lab (DE/ML) | Vai trò |
| :--- | :--- | :--- | :--- |
| **PWA Frontend** | Vercel (Free) | Vite Dev / Docker | Giao diện cảm ứng iOS & Android + Service Worker |
| **App API & Serving** | Render / Koyeb (Free) | FastAPI (`uvicorn`) | REST API, Web Push VAPID, Event Ingestion, RecSys Serving |
| **Transactional & Vector DB** | Supabase / Neon (`pgvector`) | Postgres 16 + `pgvector` (SQLite fallback cho test) | Lưu gia đình, món ăn + vector 16 chiều, check-in, vote, chốt sổ |
| **Edge Buffer & Online Features** | Upstash Redis | Redis 7 | Redis Streams (`events:mobile:raw`) + Online Feature Store |
| **Streaming & Lakehouse** | — | Redpanda/Kafka + MinIO + PySpark | Schema validation, DLQ, Bronze/Silver Parquet |
| **DWH & Analytics** | — | Postgres DWH + dbt Core + Metabase | Gold Star Schema, dbt tests, BI Dashboard |
| **Orchestration & MLOps** | GitHub Actions (Cron) | Apache Airflow + Evidently AI | Nhắc bữa/chốt sổ đúng giờ; ETL, Drift, Retrain, Cloud Sync |

---

## 2. Thiết kế Tầng Ứng dụng & Trải nghiệm Gia đình (Mobile-first PWA)

### 2.1. Định danh & Bảo mật tối giản
- **Mã PIN 4 số dùng chung** cho cả gia đình, xác thực qua `POST /api/v1/auth/verify-pin`, trả về token ký HMAC lưu vào `localStorage`.
- **Chọn vai trò 1 chạm** (`Ba`, `Mẹ`, `Anh`, `Em` hoặc thêm thành viên mới) lưu vào `localStorage` để lần sau mở app dùng ngay.
- **Phân quyền ngang nhau:** Bất kỳ thành viên nào cũng có thể điểm danh, vote, thêm món tủ, đề xuất thực đơn, quay vòng quay, và xác nhận chốt sổ khi nấu bữa đó.

### 2.2. Native Web Push (VAPID) đa nền tảng (Android & iOS 16.4+)
- Sử dụng chuẩn **Web Push VAPID** lưu subscription trực tiếp trong bảng `push_subscriptions` trên PostgreSQL (không phụ thuộc dịch vụ trung gian trả phí).
- **Onboarding riêng cho iOS Safari:** Tự động phát hiện iOS chưa chạy ở chế độ `standalone`. Hiển thị hướng dẫn trực quan 2 bước:
  1. Chạm nút **Chia sẻ (Share)** trên thanh Safari.
  2. Chọn **"Thêm vào Màn hình chính" (Add to Home Screen)** rồi mở app từ icon để bật thông báo.

### 2.3. Mô hình Món ăn & Thực đơn (Dish vs. Menu Combo)
- **Kho món ăn (Catalog):** Seed sẵn **~80 món cơm nhà Việt Nam** chia 4 nhóm:
  - `man`: Món mặn (cá kho, thịt kho, sườn xào chua ngọt, đậu hũ nhồi thịt...)
  - `canh`: Món canh (canh chua, canh rau ngót, canh bí đỏ, canh cải...)
  - `xao`: Món xào / luộc / rau (rau muống xào tỏi, su su xào, cải thìa luộc...)
  - `don`: Món đơn / món nước / ăn nhanh (phở bò, bún riêu, cơm chiên, bún thịt nướng...)
- Mỗi món gắn `tags` (`hot_weather`, `rainy_cold`, `all_weather`, `quick`, `kids_friendly`, `chay`), `prep_minutes`, `is_vegetarian`, `spicy_level`, và **vector embedding 16 chiều** (tính tự động khi seed hoặc khi người nhà thêm món mới).
- **Thực đơn gợi ý & vote:** Giao diện hiển thị **Thực đơn hoàn chỉnh** (Combo `Mặn + Canh + Xào` hoặc `Món đơn`), nhưng mọi vote và chốt sổ đều lưu kèm `dish_ids[]` để RecSys học khẩu vị chi tiết từng món và độ hợp cặp món.

### 2.4. Luồng Điểm danh, Vote & Chốt sổ (2 mốc mỗi bữa)
1. **Điểm danh nhanh (`Trưa` / `Tối`):** `Có ăn` (`eating`), `Ăn muộn (để phần)` (`late` + giờ về dự kiến `eta_time`), `Không ăn` (`not_eating`).
2. **Khám phá & Vote:**
   - Hệ thống gợi ý **3 thực đơn** phù hợp bối cảnh (thời tiết + âm lịch + người ăn).
   - Thành viên có thể thả tim/vote, đổi vote, đề xuất thực đơn mới, hoặc dùng **Vòng quay "Hôm nay ăn gì?"**.
3. **Mốc 1 — Nhắc nhở (`9h30` Trưa / `15h30` Tối):** GitHub Actions kích hoạt `/api/v1/cron/trigger` gửi Web Push nhắc những thành viên chưa điểm danh/vote.
4. **Mốc 2 — Chốt sổ (`10h00` Trưa / `16h00` Tối):**
   - Phiên bữa chuyển sang trạng thái `awaiting_cook`.
   - Bắn Web Push tổng hợp số người ăn, danh sách ăn muộn + giờ về, và thực đơn đang dẫn đầu.
   - **Đợi người nấu quyết định:**
     - Nếu người nấu bấm **"Chốt theo gợi ý" (`accepted_suggestion`)**: Hệ thống chốt **Top-1 theo số vote**; nếu **hòa phiếu hoặc chưa ai vote**, tự động lấy **Top-1 theo điểm RecSys**.
     - Nếu người nấu **tự chọn món khác (`cook_override`)**: Hệ thống ghi nhận món thực tế được nấu và đánh dấu tín hiệu `cook_override_menu` để RecSys học lại.
   - Sau khi chốt, app chuyển sang `finalized` và bắn Web Push thông báo thực đơn chốt cho cả nhà.

---

## 3. Mobile Touch Event Schema (JSON)

Chỉ thu thập hành vi cảm ứng thực tế trên thiết bị di động (tuyệt đối không thu mouse hover):

```json
{
  "event_id": "uuid-v4",
  "household_id": "family_main",
  "member_id": "member_me",
  "session_id": "sess-uuid",
  "meal_session_id": "meal-2026-12-03-dinner",
  "event_type": "card_dwell",
  "device_os": "ios",
  "model_variant": "champion_v1",
  "schema_version": "1.0",
  "client_ts": "2026-12-03T15:40:12.120+07:00",
  "payload": {
    "menu_id": "combo_1",
    "dish_ids": ["dish_001", "dish_035", "dish_052"],
    "dwell_ms": 4200
  }
}
```

| `event_type` | Thời điểm phát sinh | `payload` chính |
| :--- | :--- | :--- |
| `app_open` | Mở PWA (hoặc mở từ màn hình chính) | `standalone`, `viewport_w`, `viewport_h` |
| `push_click` | Mở app từ Web Push notification | `notification_type` (`reminder`/`cutoff`/`final`) |
| `checkin_submit` | Chọn Có ăn / Không ăn / Ăn muộn | `meal_slot`, `status`, `eta_time` |
| `menu_impression` | Card thực đơn hiển thị ≥50% viewport | `menu_id`, `dish_ids[]`, `rank_position` |
| `card_dwell` | Thời gian dừng mắt trên card (`IntersectionObserver`) | `menu_id`, `dish_ids[]`, `dwell_ms` |
| `card_swipe` | Vuốt trái/phải qua card | `menu_id`, `direction` |
| `scroll_depth` | Mức cuộn sâu tối đa trong phiên | `max_scroll_pct`, `page` |
| `menu_tap` | Chạm mở chi tiết thực đơn | `menu_id`, `dish_ids[]` |
| `vote_cast` / `vote_change` | Vote hoặc đổi vote sang thực đơn khác | `menu_id`, `prev_menu_id`, `dish_ids[]` |
| `wheel_spin` / `wheel_accept` | Quay vòng quay / đưa kết quả vào bình chọn | `result_menu_id`, `dish_ids[]`, `accepted` |
| `cook_confirm_suggestion` | Người nấu bấm Chốt theo gợi ý Top-1 | `suggested_menu_id`, `final_menu_id`, `was_tie` |
| `cook_override_menu` | Người nấu tự đổi món ngoài Top-1 gợi ý | `suggested_menu_id`, `final_menu_id`, `dish_ids[]` |

---

## 4. Tầng Dữ liệu, Medallion & Star Schema (Phase 2)

1. **Streaming Ingestion:**
   - Cloud FastAPI đẩy JSON event vào **Upstash Redis Streams** (`events:mobile:raw`) và lưu backup vào `mobile_events`.
   - Local Bridge đọc theo Consumer Group (ACK sau khi gửi thành công) → publish vào **Redpanda/Kafka** (`mobile.touch.events`), kiểm tra schema; bản ghi lỗi đẩy vào `mobile.touch.dlq`.
   - Kafka Consumer gom micro-batch ghi **Parquet** phân vùng `dt=YYYY-MM-DD/household_id=...` lên **MinIO (`bronze/`)**.
2. **Enrichment (Ngoại cảnh):**
   - **Open-Meteo API** (nhiệt độ, lượng mưa, độ ẩm, mã thời tiết tại TP.HCM / cấu hình tọa độ).
   - **Lịch Âm/Dương Việt Nam** (ngày âm lịch, Rằm ngày 15, Mùng 1, ngày lễ Việt Nam).
3. **Lakehouse & Transformation:**
   - **Bronze (`MinIO`):** Raw events + raw weather + lunar calendar snapshots.
   - **Silver (`PySpark` on-demand):** Deduplicate theo `event_id`, chuẩn hóa `Asia/Ho_Chi_Minh`, tính `session_dwell`, gắn `weather_bucket` (`hot` / `rainy_cool` / `mild`), xuất Parquet Silver & load staging PostgreSQL DWH.
   - **Gold (`dbt Core` trên PostgreSQL DWH — Star Schema + Data Quality tests):**
     - **Dimensions:** `dim_member`, `dim_dish`, `dim_menu_combo`, `dim_date_lunar`, `dim_weather`.
     - **Facts:** `fact_meal_checkin`, `fact_touch_event`, `fact_menu_vote`, `fact_meal_outcome`, `fact_rec_serving_log`.
     - **dbt Tests:** `not_null`, `unique`, `accepted_values`, `relationships`, freshness, và rule tách biệt tuyệt đối giữa `family_main` và `sim_benchmark`.
4. **BI Analytics (Metabase):**
   - Dashboard thói quen ăn uống gia đình, món tủ theo thời tiết (nóng vs mưa), tần suất ăn muộn, tỷ lệ chấp nhận gợi ý (`Acceptance Rate`), tỷ lệ override của người nấu, và so sánh Online/Offline metrics của Champion vs. Challenger.

---

## 5. RecSys, Feature Store & Champion–Challenger (Phase 1 + Phase 3)

### 5.1. Dual-mode Isolation (`household_id`)
- `family_main`: Gia đình thật — chạy **Champion v1** ổn định ngay từ ngày đầu, không bao giờ bị trộn với dữ liệu giả lập.
- `sim_benchmark`: Bộ sinh dữ liệu tổng hợp (6–12 tháng lịch sử bữa ăn + sự kiện chạm + kịch bản **Data Drift** theo mùa/thay đổi khẩu vị) dùng để train, đánh giá offline/online và demo hệ thống quy mô lớn.

### 5.2. Champion v1 (Hoạt động ngay ở Phase 1)
Kết hợp 4 tín hiệu cho 3 thực đơn đề xuất mỗi bữa:
1. **Recency Decay (Chống ngán):** Giảm mạnh điểm nếu món ăn vừa xuất hiện trong 3–7 bữa gần nhất.
2. **Context Fit (Thời tiết & Âm lịch):**
   - Trời nóng (`>= 32°C`): ưu tiên canh thanh mát, đồ luộc/gỏi/xào nhẹ.
   - Trời mưa hoặc mát/lạnh (`<= 26°C` hoặc có mưa): ưu tiên món kho, rim, canh nóng, lẩu/bún phở nóng.
   - Ngày Mùng 1 / Rằm âm lịch: tự động ưu tiên ít nhất 1 lựa chọn thanh đạm / món chay.
3. **Member Preference Vector (`pgvector` 16 chiều):** Tính centroid vector từ lịch sử vote + bữa đã chốt của chính những thành viên đã điểm danh `Có ăn` / `Ăn muộn` trong bữa đó, so độ tương đồng cosine với vector của từng món.
4. **Combo Pairing Balance:** Ghép hài hòa `Mặn + Canh + Xào` (hoặc `Món đơn` cân đối thời gian nấu).

### 5.3. Vòng lặp Challenger & Data Drift (Phase 3)
- **Feature Store:** Offline Parquet trên `MinIO` (`gold/features/`) + Online features trên `Redis` + Embeddings trên `pgvector`.
- **Challenger Training:** LightGBM Ranker / Contextual Bandit train trên chuỗi thời gian hold-out.
- **Evaluation Gate:** So sánh `Recall@3`, `NDCG@3`, `MRR` trước khi cho phép rollout.
- **Drift Detection:** Evidently AI phát hiện phân phối thời tiết / khẩu vị / tỷ lệ override thay đổi → trigger Airflow DAG retrain → Shadow Mode → Canary Rollout → Promote & đồng bộ kết quả ngược lên Cloud Postgres/Redis.

### 5.4. Quy tắc Idempotency, Cô lập dữ liệu & Ownership Đồng bộ Hai Chiều
Để tránh trùng lặp sự kiện, ghi đè chéo dữ liệu gia đình thật hoặc lỗi do retry khi nối Cloud ↔ Local Lab:

1. **Deduplication `event_id` xuyên suốt pipeline:**
   - Cloud DB (`mobile_events.event_id` là Primary Key/UNIQUE) ghi nhận qua savepoint trước khi đẩy vào Redis Streams `events:mobile:raw` — nhờ đó các batch retry hoặc request đồng thời không bao giờ đẩy trùng vào stream.
   - Các bảng PostgreSQL staging và DWH bắt buộc khai báo `UNIQUE (event_id)`.
   - `redis_to_kafka.py` dùng **Redis Consumer Group** (`XREADGROUP` + `XACK` chỉ sau khi Kafka/DLQ xác nhận ghi thành công) kết hợp kiểm tra dedup phía consumer (`INSERT ... ON CONFLICT (event_id) DO NOTHING`).
2. **Ownership tường minh theo từng loại dữ liệu (tuyệt đối không ghi đè mù):**
   - **Trạng thái bữa ăn trực tiếp** (`meal_sessions`, `meal_checkins`, `menu_votes`, xác nhận chốt sổ của người nấu): **Cloud PostgreSQL là Source of Truth duy nhất.** Job đồng bộ từ local lab phải kiểm tra `meal_session_id` + `updated_at` / version để bản cũ không bao giờ ghi đè vote hoặc quyết định mới hơn của gia đình.
   - **Tài nguyên ML** (dish embeddings, Top-K scores, trọng số Challenger): **Local Lab sản xuất** kèm `model_version` và `generated_at`. Cloud chỉ tráo con trỏ (pointer) sang bản mới nếu `model_version` lớn hơn bản hiện hành **và** đã vượt qua bước validation (`Recall@3` / `NDCG@3` / schema check).
3. **Cô lập tuyệt đối `family_main` và `sim_benchmark`:**
   - Tại **Ingestion API**: từ chối HTTP `403` nếu payload khai báo `household_id` khác với household đã xác thực trong token.
   - Tại **Sync, dbt & Query**: luôn gắn filter `household_id` và kiểm tra dbt test đảm bảo dữ liệu giả lập `sim_benchmark` không bao giờ rò rỉ vào trạng thái `family_main`.

---

## 6. Cấu trúc Monorepo & Lộ trình 3 Phase

```text
cooking/
├── docs/
│   └── ARCHITECTURE.md          # Tài liệu kiến trúc tổng thể (file này)
├── apps/
│   ├── pwa/                     # Vite + React + TS + Tailwind + Service Worker (Vercel)
│   └── api/                     # FastAPI + Web Push + RecSys Champion v1 + Seed 80 món (Render)
├── data-platform/               # [Phase 2] Docker Compose, Redpanda, MinIO, PySpark, dbt, Airflow, Metabase
├── ml/                          # [Phase 3] Simulator, Feature Store, LightGBM Challenger, Evidently Drift
├── .github/workflows/           # GitHub Actions Cron (9:30, 10:00, 15:30, 16:00 VN) + CI
├── docker-compose.dev.yml       # Môi trường dev local cho Phase 1 (Postgres pgvector + Redis + API + PWA)
├── .env.example
└── README.md
```

- **Phase 1 (Hiện tại):** PWA Mobile-first + FastAPI + Postgres/pgvector (SQLite dev fallback) + 80 món Việt + Open-Meteo + Lịch Âm VN + Native Web Push (VAPID) + Mobile Touch Event Tracking (Redis Streams) + GitHub Actions Cron.
- **Phase 2:** Local Data Engineering Stack (Redpanda/Kafka + DLQ → MinIO Bronze Parquet → PySpark Silver → Postgres DWH + dbt Core Gold Star Schema + Airflow + Metabase).
- **Phase 3:** Family Simulator (6–12 tháng + Drift) + Offline/Online Feature Store + Challenger LightGBM + Offline Eval Gate + Evidently AI + Shadow/Canary + Cloud Sync.

---

## 7. Checklist Triển khai Cloud Miễn phí (\$0/tháng)

1. **PostgreSQL + pgvector:** Tạo project miễn phí trên **Supabase** hoặc **Neon**, chạy `CREATE EXTENSION IF NOT EXISTS vector;`, lấy `DATABASE_URL`.
2. **Redis + Redis Streams:** Tạo database miễn phí trên **Upstash**, lấy `REDIS_URL` (`rediss://...`).
3. **VAPID Keys cho Web Push:** Sinh cặp khóa VAPID một lần bằng script Python và cấu hình `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`.
4. **Backend API:** Deploy `apps/api` lên **Render** (hoặc **Koyeb**) với các biến môi trường trong `.env.example`.
5. **Frontend PWA:** Deploy `apps/pwa` lên **Vercel** (Root Directory: `apps/pwa`), cấu hình `VITE_API_BASE_URL` trỏ tới URL backend.
6. **Scheduled Notifications:** Thêm `API_BASE_URL` và `CRON_SECRET` vào **GitHub Repository Secrets** để `.github/workflows/meal-notifications.yml` tự chạy 4 mốc giờ mỗi ngày.
