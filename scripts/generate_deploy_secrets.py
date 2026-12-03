"""Generate fresh production secrets for Cloud Free-Tier deployment (Render + GitHub Actions)."""

import secrets
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1] / "apps" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.services.webpush import generate_vapid_keypair  # noqa: E402


def main() -> None:
    app_secret_key = secrets.token_urlsafe(32)
    cron_secret = secrets.token_urlsafe(24)
    vapid_public_key, vapid_private_key = generate_vapid_keypair()

    print(f"APP_SECRET_KEY={app_secret_key}")
    print(f"CRON_SECRET={cron_secret}")
    print(f"VAPID_PUBLIC_KEY={vapid_public_key}")
    print(f"VAPID_PRIVATE_KEY={vapid_private_key}")


if __name__ == "__main__":
    main()
