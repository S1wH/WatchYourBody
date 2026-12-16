# Полный гайд: Fornex + GitHub Actions

## 0. Что понадобится

- VPS Fornex с Ubuntu/Debian, доступ по SSH (в примерах — `root@<IP>`).
- Домен или поддомен. Можно начать с выданного `413177.fornex.cloud`, позже подключить `watchyourbody.com`.
- Репозиторий проекта на GitHub.
- Локальный Git на Windows.
- Node.js 20+ и Python 3.12+ на сервере (Node нужен для сборки фронтенда в `deploy.sh`).

## 1. Первый вход на сервер

```bash
ssh root@<IP-сервера>
```

Обновите систему и поставьте пакеты:

```bash
apt update
apt upgrade -y
apt install -y git python3 python3-venv python3-pip nginx redis-server curl
```

Проверьте версии:

```bash
python3 --version    # 3.12+
node --version       # если нет или старый:
npm --version
```

Если Node нет или версия ниже 20:

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
apt install -y nodejs
node --version
```

## 2. Код проекта на сервере

Если проект уже лежит в `/root/WatchYourBody`, переходите к следующему шагу. Иначе:

```bash
cd /root
git clone <URL-репозитория> WatchYourBody
cd /root/WatchYourBody
```

Проверьте, что это нужная ветка:

```bash
git branch --show-current   # должна быть main
git log --oneline -5
```

## 3. Python-окружение

```bash
cd /root/WatchYourBody
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt
```

Проверка:

```bash
python -c "import fastapi, celery, pywebpush; print('deps ok')"
```

## 4. Файл `.env`

```bash
cd /root/WatchYourBody
cp .env.example .env
nano .env
chmod 600 .env
```

Минимум для работы:

```env
WYB_PUBLIC_URL=https://watchyourbody.com
WYB_ALLOWED_HOSTS=watchyourbody.com,www.watchyourbody.com
WYB_TRUST_PROXY=true
WYB_INVITE_CODE=<длинный случайный код>
WYB_ADMIN_EMAIL=<ваша почта>
WYB_DEV_MODE=false
WYB_ENABLE_DOCS=false

WYB_DB_PATH=/root/WatchYourBody/backend/data/watchyourbody.db
WYB_UPLOAD_DIR=/root/WatchYourBody/backend/data/uploads
WYB_CHAT_MEDIA_DIR=/root/WatchYourBody/backend/data/chat_media

REDIS_URL=redis://127.0.0.1:6379/0
CELERY_TASK_ALWAYS_EAGER=false

VAPID_PUBLIC_KEY=<ключ>
VAPID_PRIVATE_KEY_PATH=/root/WatchYourBody/backend/data/vapid_private.pem
VAPID_SUBJECT=mailto:<ваша почта>

SMTP_HOST=smtp.yandex.ru
SMTP_PORT=465
SMTP_SSL=true
SMTP_STARTTLS=false
SMTP_USERNAME=<почта>
SMTP_PASSWORD=<пароль приложения>
SMTP_FROM=WatchYourBody <<почта>>
```

Если домен ещё не подключён, временно:

```env
WYB_PUBLIC_URL=http://<IP>
WYB_ALLOWED_HOSTS=<IP>
```

Каталоги данных:

```bash
mkdir -p backend/data/uploads backend/data/chat_media
chmod 700 backend/data backend/data/uploads backend/data/chat_media
```

Проверка конфигурации:

```bash
cd /root/WatchYourBody
source .venv/bin/activate
python run.py doctor
```

## 5. Redis

```bash
systemctl enable --now redis-server
redis-cli ping
```

Должно быть `PONG`. Если Redis старый (5.x), обновите его: современный Celery/kombu требует Redis 6+.

## 6. Сборка фронтенда

```bash
cd /root/WatchYourBody/frontend
npm ci
npm run build
cd ..
```

Если видите `tsc: Permission denied`:

```bash
rm -rf node_modules
npm ci
npm run build
```

Это значит, что `node_modules` был скопирован с другой ОС.

## 7. Первый ручной запуск

```bash
cd /root/WatchYourBody
source .venv/bin/activate
python run.py start --host 127.0.0.1 --port 8000 --no-worker
```

В другом терминале:

```bash
curl http://127.0.0.1:8000/api/health
```

Должно вернуться `{"status":"ok"}`. Остановите `Ctrl+C`.

Если нужен администратор:

```bash
cd /root/WatchYourBody/backend
../.venv/bin/python scripts/create_user.py --email you@example.com --name "Ваше имя" --admin
```

Либо задайте `WYB_ADMIN_EMAIL` и перезапустите приложение после регистрации аккаунта.

## 8. nginx и HTTPS

Создайте конфиг:

```bash
nano /etc/nginx/sites-available/watchyourbody
```

```nginx
server {
    listen 80;
    server_name watchyourbody.com www.watchyourbody.com;

    client_max_body_size 60m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket для чатов
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 3600s;
    }
}
```

```bash
ln -s /etc/nginx/sites-available/watchyourbody /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx
```

Сертификат:

```bash
apt install -y certbot python3-certbot-nginx
certbot --nginx -d watchyourbody.com -d www.watchyourbody.com
```

После HTTPS вернитесь в `.env` и поставьте:

```env
WYB_PUBLIC_URL=https://watchyourbody.com
WYB_ALLOWED_HOSTS=watchyourbody.com,www.watchyourbody.com
```

## 9. systemd вместо tmux

```bash
cd /root/WatchYourBody
cp deploy/fornex/watchyourbody.service /etc/systemd/system/
cp deploy/fornex/watchyourbody-worker.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now watchyourbody watchyourbody-worker
systemctl status watchyourbody watchyourbody-worker
```

Остановите старый процесс в tmux, иначе порт 8000 будет занят.

Логи:

```bash
journalctl -u watchyourbody -f
journalctl -u watchyourbody-worker -f
```

## 10. Git: подготовка репозитория

На локальной машине:

```bash
cd C:\Users\gomoz\PycharmProjects\WatchYourBody
git status
git remote -v
git branch --show-current
```

Убедитесь, что `.env`, база и медиа не попадают в Git:

```bash
git check-ignore -v .env
git check-ignore -v backend/data/watchyourbody.db
```

Если `.env` не игнорируется, исправьте `.gitignore` до коммита.

Закоммитьте и запушьте:

```bash
git add .
git commit -m "deploy: Fornex automation"
git push origin main
```

## 11. SSH-ключ для GitHub Actions

На локальной машине (PowerShell):

```powershell
ssh-keygen -t ed25519 -C "github-actions-fornex" -f $env:USERPROFILE\.ssh\fornex_deploy
```

Публичный ключ:

```powershell
Get-Content $env:USERPROFILE\.ssh\fornex_deploy.pub
```

Добавьте его на сервер:

```bash
mkdir -p /root/.ssh
nano /root/.ssh/authorized_keys
chmod 700 /root/.ssh
chmod 600 /root/.ssh/authorized_keys
```

Проверка с локальной машины:

```powershell
ssh -i $env:USERPROFILE\.ssh\fornex_deploy root@<IP> "echo connected"
```

`known_hosts`:

```powershell
ssh-keyscan <IP>
```

## 12. Секреты GitHub

GitHub → ваш репозиторий → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**:

| Secret | Значение |
| --- | --- |
| `FORNEX_HOST` | IP или домен VPS |
| `FORNEX_USER` | `root` |
| `FORNEX_SSH_KEY` | полное содержимое `fornex_deploy` (приватный ключ) |
| `FORNEX_KNOWN_HOSTS` | вывод `ssh-keyscan <IP>` |

Приватный ключ вставляйте целиком, включая строки `-----BEGIN...` и `-----END...`.

## 13. Первый автодеплой

```bash
git push origin main
```

GitHub → **Actions** → **CI and deploy**. Должны пройти два job'а: `check` и `deploy`.

Если `check` упал, деплой не запустится. Смотрите лог шага `python run.py check`.

## 14. Что делает deploy.sh

`deploy/fornex/deploy.sh`:

1. Сохраняет текущий commit.
2. Делает бэкап SQLite через `python run.py backup`.
3. `git fetch`, `git checkout main`, `git pull --ff-only`.
4. `pip install -r backend/requirements.txt`.
5. `npm ci && npm run build`.
6. `systemctl restart watchyourbody watchyourbody-worker`.
7. 15 раз проверяет `/api/health`.
8. При провале откатывает код на старый commit, пересобирает и перезапускает сервисы.

## 15. Ручной деплой и откат

Ручной запуск workflow: **Actions → CI and deploy → Run workflow**.

Ручной деплой на сервере:

```bash
cd /root/WatchYourBody
bash deploy/fornex/deploy.sh
```

Ручной откат:

```bash
cd /root/WatchYourBody
git log --oneline -10
git reset --hard <commit>
source .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend && npm ci && npm run build && cd ..
systemctl restart watchyourbody watchyourbody-worker
```

## 16. Типовые ошибки

| Ошибка | Причина и решение |
| --- | --- |
| `tsc: Permission denied` | `node_modules` с другой ОС: `rm -rf node_modules && npm ci` |
| `400 Invalid host header` | Добавьте домен/IP в `WYB_ALLOWED_HOSTS` |
| `502 Bad Gateway` | Не запущен uvicorn: `systemctl status watchyourbody` |
| PDF висит в `pending` | Не работает Redis или Celery worker |
| `attempt to write a readonly database` | Неверный `WYB_DB_PATH` или права каталога |
| WebSocket не работает | Нет `Upgrade`/`Connection` в nginx |
| Health check не проходит | Смотрите `journalctl -u watchyourbody -n 100` |
| GitHub Actions: `Permission denied (publickey)` | Неверный `FORNEX_SSH_KEY` или ключ не в `authorized_keys` |
| GitHub Actions: `Host key verification failed` | Неверный `FORNEX_KNOWN_HOSTS` |

## 17. Финальная проверка

```bash
systemctl status watchyourbody watchyourbody-worker nginx redis-server
curl https://watchyourbody.com/api/health
```

Затем откройте сайт, войдите, загрузите PDF, откройте чат и проверьте push-уведомления.
