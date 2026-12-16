"""Generate VAPID keys for Web Push.

Run from the backend directory:
    python scripts/generate_vapid_keys.py

Copy the printed VAPID_PUBLIC_KEY into .env. The private key is written to
VAPID_PRIVATE_KEY_PATH (backend/data/vapid_private.pem by default).
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import VAPID_PRIVATE_KEY_PATH  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from py_vapid import Vapid  # noqa: E402


def main() -> int:
    path = Path(VAPID_PRIVATE_KEY_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        print(f"Файл уже существует: {path}")
        print("Удалите его вручную, если хотите перевыпустить ключи.")
        return 1

    vapid = Vapid()
    vapid.generate_keys()
    vapid.save_key(str(path))
    if os.name == "posix":
        os.chmod(path, 0o600)

    raw = vapid.public_key.public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    public = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    print(f"VAPID_PRIVATE_KEY_PATH={path}")
    print(f"VAPID_PUBLIC_KEY={public}")
    print("Добавьте обе строки в .env (public key можно хранить в переменной).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
