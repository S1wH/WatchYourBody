# Бесплатный хостинг WatchYourBody

## Коротко

Рекомендую **PythonAnywhere Free**:

- веб-приложение не засыпает после простоя;
- диск постоянный, поэтому SQLite-база не пропадает;
- банковская карта не нужна;
- есть бесплатный поддомен и HTTPS;
- FastAPI запускается через WSGI-адаптер `a2wsgi` (файл уже лежит в `deploy/pythonanywhere/wsgi.py`).

Ограничения бесплатного тарифа: адрес вида `username.pythonanywhere.com` (свой домен — на платном плане), 512 МБ диска, 100 CPU-секунд в день и один веб-апп. Для личного трекера этого хватает с запасом.

## Сравнение вариантов (2026)

| Площадка | Всегда онлайн | Постоянный диск | Карта | Подходит для SQLite |
| --- | --- | --- | --- | --- |
| **PythonAnywhere Free** | да | да, 512 МБ | нет | **да**, через WSGI-адаптер |
| Render Free | нет: сон через 15 минут | нет, диск эфемерный | нет | только с внешней БД |
| Koyeb Free | нет: scale-to-zero | нет, volume недоступен | да, с hold | нет |
| Hugging Face Spaces | сон через ~48 часов | нет, диск эфемерный | нет | нет |
| Vercel Hobby | да, но serverless | нет | нет | только с Turso/внешней БД |
| Fly.io | — | volume на платном тарифе | да | бесплатного тарифа для новых аккаунтов нет |
| Российский VPS | да | да | да, оплата | да, но не бесплатно |

Тарифы меняются: перед регистрацией проверьте актуальные условия выбранной площадки.

## PythonAnywhere: пошагово

### 1. Регистрация

Откройте [pythonanywhere.com](https://www.pythonanywhere.com/registration/register/beginner/) и создайте **Beginner**-аккаунт (бесплатный). Карта не нужна. Подтвердите e-mail.

### 2. Код проекта

В Bash-консоли:

```bash
cd ~
git clone https://github.com/<ваш-логин>/WatchYourBody.git
cd WatchYourBody
```

Если репозиторий приватный, используйте токен GitHub или загрузите ZIP через **Files → Upload**.

Важно: `frontend/dist` должен быть в репозитории (он собирается локально командой `npm run build`). Node.js на PythonAnywhere не нужен.

### 3. Окружение и зависимости

```bash
mkvirtualenv wyb --python=/usr/bin/python3.13
pip install -r backend/requirements.txt
pip install a2wsgi
```

Если Python 3.13 нет, посмотрите доступные версии:

```bash
ls /usr/bin/python3*
```

и подставьте нужную. Если `mkvirtualenv` отсутствует:

```bash
python3.13 -m venv ~/.virtualenvs/wyb
source ~/.virtualenvs/wyb/bin/activate
```

### 4. Настройки

```bash
cp .env.example .env
nano .env
```

Минимум укажите публичный адрес — он нужен для OAuth-redirect'ов:

```env
WYB_PUBLIC_URL=https://<user>.pythonanywhere.com
WYB_INVITE_CODE=придумайте-код
```

Аккаунты создаются уже в приложении (почта + пароль). Код приглашения передайте девушке/друзьям: без него зарегистрироваться на публичном адресе нельзя. Если хотите вход через Google или VK ID, добавьте их ключи в `.env` по инструкции из [README](README.md#вход-через-google-и-vk-id).

Сохраните: `Ctrl+O`, Enter, `Ctrl+X`.

### 5. Веб-приложение

В панели PythonAnywhere: **Web → Add a new web app → Manual configuration → Python 3.13**.

- **Virtualenv:** `/home/<user>/.virtualenvs/wyb`
- **Code:** source `/home/<user>/WatchYourBody`, working directory `/home/<user>/WatchYourBody`
- **WSGI configuration file:** замените содержимое на:

```python
import sys
sys.path.insert(0, "/home/<user>/WatchYourBody/deploy/pythonanywhere")
from wsgi import application
```

Опционально можно добавить статические файлы, чтобы они не тратили CPU-секунды:

| URL | Directory |
| --- | --- |
| `/styles.css` | `/home/<user>/WatchYourBody/frontend/styles.css` |
| `/favicon.svg` | `/home/<user>/WatchYourBody/frontend/favicon.svg` |
| `/dist/` | `/home/<user>/WatchYourBody/frontend/dist/` |

Включите **Force HTTPS** и нажмите **Reload**.

Готово: `https://<user>.pythonanywhere.com`. Зарегистрируйте первый аккаунт в интерфейсе. Вы с девушкой должны регистрироваться на одном и том же адресе — тогда сможете добавить друг друга в друзья по коду или почте.

> Если вы обновляете приложение со старой версии без аккаунтов, измерения из прежней базы достанутся первому зарегистрированному пользователю.
>
> Вход через Google/VK ID требует исходящих запросов к их серверам. На бесплатном PythonAnywhere действует allowlist внешних адресов, поэтому OAuth может не пройти; вход по почте и паролю работает всегда.

### 6. Обновление версии

```bash
cd ~/WatchYourBody
git pull
workon wyb
pip install -r backend/requirements.txt
```

Затем **Web → Reload**. Если менялся TypeScript, пересоберите фронтенд локально и загрузите/закоммитьте `frontend/dist`.

## Бэкапы

- **CSV / JSON:** `GET /api/export/measurements.csv` и `GET /api/export/measurements.json` (каждый пользователь получает только свои данные).
- **Полная копия SQLite на сервере:**
  ```bash
  cd ~/WatchYourBody/backend/data
  sqlite3 watchyourbody.db ".backup watchyourbody-backup.db"
  ```
  Затем скачайте файл через вкладку Files.
- **Восстановление:** остановите приложение, замените `backend/data/watchyourbody.db` копией, запустите снова.

Не копируйте один `watchyourbody.db` вручную при работающем приложении: SQLite работает в WAL-режиме, свежие данные могут лежать в `-wal`-файле.

## Альтернативы

### Render Free + внешняя БД

Render даёт бесплатный веб-сервис без карты, но он засыпает через 15 минут простоя, а диск эфемерный: SQLite-файл исчезнет при перезапуске. Чтобы данные сохранялись, базу нужно вынести, например в [Turso](https://turso.tech/pricing) (SQLite-совместимая) или Postgres. Потребуется доработать слой БД в коде.

### Vercel Hobby + Turso

Vercel официально поддерживает FastAPI как serverless-функцию. Постоянного диска нет, поэтому локальный SQLite не подойдёт; нужен Turso или другая внешняя БД. Плюс: нет «сна» в привычном смысле. Минусы: холодные старты и лимит времени запроса (10 секунд на бесплатном плане).

### Почему не Koyeb, HF Spaces или Fly.io

- **Koyeb Free** — один веб-сервис, но без volumes и со scale-to-zero; SQLite потеряется при перезапуске.
- **Hugging Face Spaces** — эфемерный диск и сон; Docker Spaces для новых аккаунтов могут требовать PRO.
- **Fly.io** — бесплатного тарифа для новых аккаунтов больше нет, только trial.

## Если нужен российский хостинг

Постоянного бесплатного варианта с SQLite сейчас нет: Yandex Cloud и VK Cloud дают стартовые гранты, но они заканчиваются. Надёжнее недорогой VPS в РФ (Timeweb, Beget, Selectel и похожие) за несколько сотен рублей в месяц.

Короткая схема для VPS:

```bash
sudo apt update && sudo apt install -y python3-venv nginx
sudo git clone <repo> /opt/WatchYourBody
cd /opt/WatchYourBody
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env && nano .env
```

`/etc/systemd/system/watchyourbody.service`:

```ini
[Unit]
Description=WatchYourBody
After=network.target

[Service]
User=www-data
WorkingDirectory=/opt/WatchYourBody/backend
EnvironmentFile=/opt/WatchYourBody/.env
ExecStart=/opt/WatchYourBody/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

Nginx-локейшн:

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Затем `sudo systemctl enable --now watchyourbody` и настройте HTTPS через Let's Encrypt (`certbot`).

## Доступность из России

Бесплатные зарубежные площадки могут быть недоступны или работать нестабильно из РФ. Проверьте выбранную площадку из своей сети. Если она недоступна, российский VPS предсказуемее. WatchYourBody не обращается к внешним API: после запуска ему нужен только входящий HTTP.

## Безопасность

- Пароли аккаунтов хранятся в виде scrypt-хешей, сессии — в HttpOnly cookie.
- Задайте `WYB_INVITE_CODE`, иначе любой посетитель адреса сможет зарегистрироваться. Друзей добавляйте по коду или почте уже внутри приложения.
- HTTPS на PythonAnywhere уже есть; на VPS настройте Let's Encrypt.
- Не делитесь аккаунтом: у каждого пользователя должен быть свой вход, тогда данные остаются раздельными.
- Регулярно скачивайте CSV/JSON или серверный SQLite-бэкап.
