#!/usr/bin/env bash
# Deploy WatchYourBody on the Fornex VPS and restart systemd services.
set -euo pipefail

APP_DIR="${APP_DIR:-/root/WatchYourBody}"
VENV="${VENV:-$APP_DIR/.venv}"
BRANCH="${BRANCH:-main}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8000/api/health}"

cd "$APP_DIR"
old_commit="$(git rev-parse HEAD)"
echo "==> Deploying branch $BRANCH (currently $(git rev-parse --short HEAD))"

# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "==> Database backup"
python run.py backup || echo "!! Backup failed, continuing (check disk space)"

echo "==> Pulling code"
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"

echo "==> Installing backend dependencies"
pip install -r backend/requirements.txt

echo "==> Building frontend"
cd "$APP_DIR/frontend"
npm ci --prefer-offline
npm run build
cd "$APP_DIR"

echo "==> Updating systemd units"
install -m 644 deploy/fornex/watchyourbody.service /etc/systemd/system/watchyourbody.service
install -m 644 deploy/fornex/watchyourbody-worker.service /etc/systemd/system/watchyourbody-worker.service
systemctl daemon-reload

echo "==> Restarting services"
systemctl restart watchyourbody.service watchyourbody-worker.service

echo "==> Health check"
for attempt in $(seq 1 15); do
  if systemctl is-active --quiet watchyourbody.service \
    && systemctl is-active --quiet watchyourbody-worker.service \
    && curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
    echo "==> Deployment OK: $(git rev-parse --short HEAD)"
    exit 0
  fi
  echo "==> Health check $attempt/15 failed; retrying in 2s..."
  sleep 2
done

echo "!! Health check failed. Rolling back to $old_commit" >&2
git reset --hard "$old_commit"
pip install -r backend/requirements.txt
cd "$APP_DIR/frontend"
npm ci --prefer-offline
npm run build
cd "$APP_DIR"
systemctl restart watchyourbody.service watchyourbody-worker.service
exit 1
