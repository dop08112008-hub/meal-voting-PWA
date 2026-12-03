# Hướng dẫn Deploy Phase 1 lên Cloud Miễn phí (\$0/tháng)

Kiến trúc deploy gồm 5 mảnh ghép free-tier chạy 24/7:
- **PostgreSQL + `pgvector`**: Supabase hoặc Neon
- **Redis + Redis Streams**: Upstash
- **FastAPI Backend**: Render (Docker Free tier, dùng sẵn [render.yaml](file:///c:/cooking/render.yaml))
- **Mobile-first PWA**: Vercel
- **Lịch nhắc bữa & chốt sổ (9h30, 10h00, 15h30, 16h00 VN)**: GitHub Actions

---

## Bước 1 — Đẩy mã nguồn lên GitHub

Tạo một repository mới (Private hoặc Public) trên GitHub, sau đó chạy trong `c:\cooking`:

```powershell
git remote add origin https://github.com/<USERNAME>/<REPO_NAME>.git
git push -u origin main
```

---

## Bước 2 — Tạo PostgreSQL + `pgvector` (Supabase hoặc Neon)

### Cách A: Neon (nhanh nhất)
1. Đăng nhập [neon.tech](https://neon.tech) → **Create Project** (chọn Region gần nhất, ví dụ Singapore `ap-southeast-1`).
2. Vào **SQL Editor**, chạy 1 lệnh:
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
3. Copy chuỗi **Connection string** dạng `postgresql://...` (đã có `sslmode=require`). Backend sẽ tự chuẩn hóa sang driver `postgresql+psycopg://` khi khởi động.

### Cách B: Supabase
1. Đăng nhập [supabase.com](https://supabase.com) → **New project** (Region Singapore).
2. Vào **SQL Editor**, chạy `CREATE EXTENSION IF NOT EXISTS vector;`.
3. Vào **Project Settings → Database → Connection string (URI)** → copy URI (nên dùng Session Pooler port `5432` hoặc `6543` nếu mạng IPv4 trên Render).

---

## Bước 3 — Tạo Upstash Redis (Edge Buffer cho Touch Events)

1. Đăng nhập [upstash.com](https://upstash.com) → **Create Database** (chọn Region Singapore).
2. Copy **Redis URL** dạng `rediss://default:<PASSWORD>@<HOST>:6379`.

---

## Bước 4 — Sinh bộ Secret Keys (chạy 1 lần trên máy)

Chạy script có sẵn trong repo (không bao giờ commit output lên GitHub):

```powershell
c:\cooking\apps\api\.venv\Scripts\python.exe c:\cooking\scripts\generate_deploy_secrets.py
```

Script in ra 4 khóa: `APP_SECRET_KEY`, `CRON_SECRET`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`.

---

## Bước 5 — Deploy Backend FastAPI lên Render

1. Đăng nhập [render.com](https://render.com) → **New + → Blueprint** → chọn repo GitHub vừa đẩy.
2. Render tự đọc [render.yaml](file:///c:/cooking/render.yaml) và hiện bảng nhập biến môi trường:
   - `DATABASE_URL`: dán URI từ Bước 2
   - `REDIS_URL`: dán `rediss://...` từ Bước 3
   - `FAMILY_PIN`: đổi sang mã PIN 4 số của gia đình bạn (mặc định `1234`)
   - `CRON_SECRET`: dán từ Bước 4
   - `VAPID_PUBLIC_KEY`: dán từ Bước 4
   - `VAPID_PRIVATE_KEY`: dán từ Bước 4
   - `CORS_ORIGINS`: tạm điền `http://localhost:5173` (sẽ cập nhật lại URL Vercel ở Bước 6)
3. Bấm **Apply**. Đợi build Docker xong (~3–5 phút), mở thử:
   `https://<ten-app>.onrender.com/api/v1/health`
   → Thấy `{"status": "ok", "dish_count": 80, "member_count": 4, "db_dialect": "postgresql"}` là thành công!

> **Mẹo Free-tier Render:** Gói Free tự ngủ sau 15 phút không có truy cập; lần mở đầu mất ~30 giây để thức dậy (khi người nhà bấm thông báo hoặc Cron gọi trước lúc 9h30/15h30 sẽ giúp server ấm sẵn).

---

## Bước 6 — Deploy PWA lên Vercel & nối CORS

1. Đăng nhập [vercel.com](https://vercel.com) → **Add New… → Project** → chọn repo GitHub.
2. Cấu hình quan trọng:
   - **Root Directory**: chọn `apps/pwa`
   - **Framework Preset**: `Vite`
   - **Environment Variables**:
     - `VITE_API_BASE_URL` = `https://<ten-app>.onrender.com` *(không có dấu `/` ở cuối)*
3. Bấm **Deploy** → lấy URL Vercel (ví dụ `https://hom-nay-an-gi.vercel.app`).
4. Quay lại **Render → Environment** của service backend → cập nhật:
   - `CORS_ORIGINS` = `https://hom-nay-an-gi.vercel.app`
   Rồi bấm **Save Changes** để Render tự reload.

---

## Bước 7 — Bật lịch gửi Web Push tự động (GitHub Actions)

1. Trên GitHub repo → **Settings → Secrets and variables → Actions → New repository secret**, thêm 2 secrets:
   - `API_BASE_URL` = `https://<ten-app>.onrender.com`
   - `CRON_SECRET` = đúng giá trị `CRON_SECRET` đã điền ở Render
2. Vào tab **Actions → Meal Notifications Cron (VN UTC+7) → Run workflow** (chọn `reminder` + `dinner`) để kiểm tra nút chạy tay trả về thành công.

---

## Bước 8 — Cài lên điện thoại cho cả nhà

- **Android (Chrome):** Mở link Vercel → nhập PIN → chọn thành viên → bấm **"Bật ngay"** trên banner thông báo (hoặc menu Chrome → *Cài đặt ứng dụng*).
- **iPhone (Safari, iOS 16.4+):** Mở link Vercel trong **Safari** → chạm nút **Chia sẻ (Share)** ở thanh dưới → chọn **"Thêm vào Màn hình chính"** → thoát Safari và mở app từ icon ngoài màn hình chính → bấm **"Bật ngay"** thông báo.
