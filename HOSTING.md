# Развёртывание WatchYourBody

## Коротко

Для полного набора функций нужен сервер с постоянным диском и возможность держать фоновые процессы:

- **VPS или выделенный сервер** (рекомендуется): FastAPI + Celery-воркер + Redis + ClamAV + SQLite.
- **PythonAnywhere Free** или похожий бесплатный хостинг: можно поднять веб-часть, но бесплатный план не даёт всегда-включённого воркера, а SMTP/антивирус могут быть ограничены. Тогда используйте `CELERY_TASK_ALWAYS_EAGER=true` (PDF обрабатывается прямо в запросе) и не включайте ClamAV.
- **Render / Vercel / Koyeb / HF Spaces**: SQLite на бесплатном тарифе обычно живёт на эфемерном диске. Без внешней БД (Turso/Postgres) данные будут теряться при перезапуске.

Ниже — боевая схема на VPS с nginx и HTTPS.

## 1. Что установить

Ubuntu/Debian:

```bash
sudo apt update
sudo apt install -y python3-venv nginx redis-server clamav clamav-daemon certbot python3-certbot-nginx
```

ClamAV:

```bash
sudo freshclam
sudo systemctl enable --now clamav-daemon
```

Проверка, что clamd слушает порт 3310:

```bash
ss -lntp | grep 3310
```

## 2. Код и окружение

```bash
sudo git clone <ваш-репозиторий> /opt/WatchYourBody
cd /opt/WatchYourBody
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
nano .env
chmod 600 .env
mkdir -p backend/data backend/data/uploads
chmod 700 backend/data backend/data/uploads
```

Минимальный `.env` для боевого сервера:

```env
WYB_PUBLIC_URL=https://your-domain.ru
WYB_ALLOWED_HOSTS=your-domain.ru
WYB_TRUST_PROXY=true
WYB_INVITE_CODE=придумайте-код
WYB_DEV_MODE=false
WYB_ENABLE_DOCS=false

WYB_DB_PATH=/opt/WatchYourBody/backend/data/watchyourbody.db
WYB_UPLOAD_DIR=/opt/WatchYourBody/backend/data/uploads

REDIS_URL=redis://127.0.0.1:6379/0
CELERY_TASK_ALWAYS_EAGER=false

CLAMAV_HOST=127.0.0.1
CLAMAV_PORT=3310

SMTP_HOST=smtp.yandex.ru
SMTP_PORT=465
SMTP_SSL=true
SMTP_STARTTLS=false
SMTP_USERNAME=you@yandex.ru
SMTP_PASSWORD=пароль-приложения
SMTP_FROM=WatchYourBody <you@yandex.ru>
```

`WYB_TRUST_PROXY=true` ставьте только если перед uvicorn действительно ваш nginx. Иначе клиент сможет подделать IP через `X-Forwarded-For`.

## 3. Systemd: веб и воркер

`/etc/systemd/system/watchyourbody.service`:

```ini
[Unit]
Description=WatchYourBody web
After=network.target redis-server.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/opt/WatchYourBody/backend
EnvironmentFile=/opt/WatchYourBody/.env
ExecStart=/opt/WatchYourBody/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

`/etc/systemd/system/watchyourbody-worker.service`:

```ini
[Unit]
Description=WatchYourBody Celery worker
After=network.target redis-server.service
Requires=redis-server.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/opt/WatchYourBody/backend
EnvironmentFile=/opt/WatchYourBody/.env
ExecStart=/opt/WatchYourBody/.venv/bin/celery -A app.celery_app.celery worker --loglevel=info --concurrency=1
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

На Windows для разработки Celery запускается с `--pool=solo`.

Запуск:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now watchyourbody watchyourbody-worker
sudo systemctl status watchyourbody watchyourbody-worker
```

## 4. nginx и HTTPS

```nginx
server {
    listen 80;
    server_name your-domain.ru;

    client_max_body_size 20m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
    }
}
```

`client_max_body_size 20m` обязателен: дефолтный лимит nginx в 1 МБ не даст загрузить PDF или аватар.

HTTPS:

```bash
sudo certbot --nginx -d your-domain.ru
```

## 5. Первый администратор

Скрипты создания администратора требуют интерактивного терминала и подтверждения фразой. Запускайте их только по SSH, от оператора сервера:

```bash
cd /opt/WatchYourBody/backend
/opt/WatchYourBody/.venv/bin/python scripts/create_user.py \
  --email you@example.com --name "Ваше имя" --admin
```

До запуска закройте скрипты и секреты от остальных:

```bash
chmod 700 /opt/WatchYourBody/backend/scripts
chmod 600 /opt/WatchYourBody/.env
```

Веб-пользователь приложения не должен иметь shell-доступа к серверу и не должен быть владельцем каталога `backend/scripts`.

Или выдать права существующему аккаунту:

```bash
sudo -u www-data /opt/WatchYourBody/.venv/bin/python scripts/make_admin.py --email you@example.com
```

Журнал входов из консоли:

```bash
sudo -u www-data /opt/WatchYourBody/.venv/bin/python scripts/show_logins.py --limit 50
```

## 6. Redis и ClamAV через Docker (альтернатива apt)

Если не хотите ставить сервисы в систему:

```bash
docker compose up -d redis clamav
```

В `.env` оставьте `REDIS_URL=redis://127.0.0.1:6379/0` и `CLAMAV_HOST=127.0.0.1`. Для ClamAV из контейнера первый запуск может быть долгим (обновление баз).

## 7. Бэкапы

```bash
cd /opt/WatchYourBody/backend/data
sqlite3 watchyourbody.db ".backup watchyourbody-backup.db"
```

Или экспорт из приложения:

- `GET /api/export/measurements.csv`
- `GET /api/export/measurements.json`

Не копируйте один `.db` при работающем приложении: в WAL-режиме свежие данные могут лежать в `-wal`.

## 8. Проверка после деплоя

```bash
curl -I https://your-domain.ru/
curl https://your-domain.ru/api/health
```

Ожидается `200`, заголовки CSP/HSTS и `{"status":"ok"}`. Затем:

1. Зарегистрируйте аккаунт (или создайте через CLI).
2. Загрузите PDF.
3. Убедитесь, что задача перешла из `pending` в `done` (в интерфейсе).
4. Проверьте, что письмо подтверждения/сброса пароля доходит.
5. Откройте `#/admin` под администратором.

## 9. Безопасность

- HTTPS обязателен; HSTS включается приложением.
- `.env` → `600`, каталог данных → `700`.
- Не включайте `WYB_DEV_MODE` и `WYB_ENABLE_DOCS` в продакшене.
- Задайте `WYB_INVITE_CODE`, иначе регистрация открыта всем.
- Redis и ClamAV не выставляйте в интернет: слушают localhost или закрытую сеть.
- Регулярно обновляйте зависимости: `pip install -r backend/requirements.txt`, `npm audit`.
- Подробный отчёт по безопасности: `SECURITY.md` (если файл есть в репозитории).

## 10. Доступность из России

Зарубежные облака могут быть недоступны или работать нестабильно из РФ. Если вы в России, российский VPS обычно предсказуемее. Приложению нужен входящий HTTP и исходящий SMTP для писем.
