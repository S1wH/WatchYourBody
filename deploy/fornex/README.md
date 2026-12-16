# Автодеплой WatchYourBody на Fornex

Схема: GitHub Actions → SSH → `deploy.sh` на VPS → systemd перезапускает web и Celery worker.

## 1. Один раз на сервере

```bash
cd /root/WatchYourBody
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
```

Создайте `.env` (см. `.env.example`) и проверьте:

```bash
python run.py doctor
```

Установите Redis и nginx, если ещё не установлены:

```bash
apt update
apt install -y redis-server nginx
systemctl enable --now redis-server nginx
```

Установите systemd-сервисы:

```bash
cp /root/WatchYourBody/deploy/fornex/watchyourbody.service /etc/systemd/system/
cp /root/WatchYourBody/deploy/fornex/watchyourbody-worker.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now watchyourbody watchyourbody-worker
systemctl status watchyourbody watchyourbody-worker
```

Остановите старый ручной процесс из tmux, чтобы порт 8000 не был занят.

## 2. SSH-ключ для GitHub Actions

На своём компьютере:

```bash
ssh-keygen -t ed25519 -C "github-actions-fornex" -f ~/.ssh/fornex_deploy
```

Публичный ключ добавьте на сервер:

```bash
cat ~/.ssh/fornex_deploy.pub
# на Fornex:
echo "ssh-ed25519 ..." >> /root/.ssh/authorized_keys
chmod 600 /root/.ssh/authorized_keys
```

Приватный ключ (`~/.ssh/fornex_deploy`) целиком положите в GitHub Secret `FORNEX_SSH_KEY`.

## 3. Секреты GitHub

Settings → Secrets and variables → Actions:

| Secret | Значение |
| --- | --- |
| `FORNEX_HOST` | IP или домен VPS |
| `FORNEX_USER` | `root` |
| `FORNEX_SSH_KEY` | приватный SSH-ключ |
| `FORNEX_KNOWN_HOSTS` | вывод `ssh-keyscan <host>` |

`FORNEX_KNOWN_HOSTS` получается так:

```bash
ssh-keyscan <IP-или-домен>
```

## 4. Как работает деплой

При пуше в `main` GitHub Actions:

1. Ставит зависимости.
2. Запускает `python run.py check`: сборка фронтенда, pytest, ruff, pip-audit, npm audit.
3. По SSH запускает `deploy/fornex/deploy.sh`:
   - делает бэкап базы;
   - `git pull --ff-only`;
   - `pip install`;
   - `npm ci && npm run build`;
   - перезапускает `watchyourbody` и `watchyourbody-worker`;
   - проверяет `/api/health`;
   - при неудаче откатывается на предыдущий коммит.

## 5. Ручной запуск

Actions → **CI and deploy** → **Run workflow**.

## Замечание по безопасности

Сервисы запускаются от `root`, потому что проект лежит в `/root`. Для публичного сервера лучше перенести проект в `/opt/WatchYourBody`, создать отдельного пользователя `watchyourbody` и запускать systemd-сервисы от него.
