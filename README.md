# WatchYourBody

Личный трекер состава тела: загружаете PDF-отчёт InBody из зала, приложение распознаёт показатели, складывает их в SQLite и показывает динамику на графиках и интерактивной карте тела.

Интерфейс минималистичный, адаптивный, с тёмной и светлой темами. Можно вести дневник вдвоём: у каждого аккаунта свои данные, а друзьям видны только основные показатели.

## Возможности

- **Импорт PDF InBody** (в том числе отчёты DDX Fitness): вес, мышцы, жир, вода, белок, кости, висцеральный жир, ИМТ, обмен веществ, норма калорий, идеальный вес, оценка InBody и сегменты рук/ног/туловища. Из документа читаются имя, возраст и пол; если пол расходится с профилем, приложение сначала показывает подтверждение с данными отчёта.
- **Обзор** последнего измерения, дельты к предыдущему, состав тела и история.
- **Графики** по основным показателям с переключением периода (всё время / 6 месяцев / 1 год); жир показан в %, кг и висцеральным жиром.
- **Тело** — интерактивная схема: мужская или женская фигура в зависимости от пола в профиле, переключение «мышцы / жир», выбор сегмента, процент нормы, нормальный вес в кг и явная шкала «ниже / норма / выше».
- **Профиль** — смена аватара, почты и пола; пол влияет на схему тела. Рядом блок настроек с размером шрифта.
- **Аккаунты**: регистрация по почте с подтверждением адреса, сброс пароля по ссылке, журнал входов. У каждого пользователя изолированные данные.
- **Админ-панель**: поиск пользователей, просмотр сессий и журнала входов, сброс пароля, завершение сессий, выдача прав администратора.
- **Фоновая обработка PDF** через Celery + Redis; антивирусная проверка через ClamAV.
- **Друзья**: заявки по почте или коду, просмотр прогресса друга. Другу видны только основные показатели — вес, мышцы, жир, висцеральный жир, ИМТ и оценка InBody, без сегментов и остальных деталей.
- **Чаты с друзьями**: отдельная вкладка, список разговоров, новые чаты только с друзьями, эмодзи-пикер, отправка фото и видео с отображением прямо в переписке.
- **Повторная загрузка** отчёта за ту же дату обновляет запись, а не создаёт дубликат.
- **Экспорт CSV / JSON** для бэкапа или Excel.
- **Тёмная/светлая тема**, запоминается в браузере.

## Стек

| Слой | Технологии |
| --- | --- |
| Frontend | HTML, CSS, TypeScript (без фреймворка, компиляция через `tsc`) |
| Backend | Python 3.12+, FastAPI, pdfplumber, Pillow |
| База данных | SQLite (стандартный модуль `sqlite3`, без ORM) |
| Очередь | Celery + Redis |
| Антивирус | ClamAV (clamd) |
| Авторизация | Сессии в HttpOnly cookie, scrypt-хеши, подтверждение почты, сброс пароля, журнал входов |

## Быстрый старт

Нужны Python 3.12+ и Node.js 20+ (Node нужен только для сборки фронтенда).

**Один вход для всего проекта:**

```powershell
python run.py setup   # зависимости backend + frontend
python run.py dev     # сборка фронтенда, uvicorn и Celery-воркер (если доступен Redis)
```

`run.py dev` сам включит `CELERY_TASK_ALWAYS_EAGER=true`, если Redis не найден, чтобы загрузка PDF работала и без воркера. Откройте <http://127.0.0.1:8000>.

Другие команды:

| Команда | Что делает |
| --- | --- |
| `python run.py build` | Собирает TypeScript-фронтенд |
| `python run.py dev` | Запуск в режиме разработки с reload |
| `python run.py start` | Запуск без reload; использует готовый `frontend/dist` (с `--build` соберёт заново) |
| `python run.py worker` | Только Celery-воркер |
| `python run.py doctor` | Проверка Python, Node, dist, Redis, ClamAV и каталога базы |
| `python run.py test` | Сборка фронтенда + pytest |
| `python run.py check` | Тесты + `pip-audit`/`npm audit` |

**Вручную**, если нужен полный контроль:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..\frontend
npm install
npm run build
cd ..\backend
python -m uvicorn app.main:app --reload --port 8000
```

Для фоновой обработки PDF отдельно нужен Redis и воркер:

```powershell
docker run -d -p 6379:6379 redis:7-alpine
cd backend
python -m celery -A app.worker.celery_app.celery worker --loglevel=info --pool=solo
```

Готовый скомпилированный JS лежит в `frontend/dist`; после правок TypeScript выполните `npm run build`.

### Настройки

Скопируйте `.env.example` в `.env` в корне проекта:

```powershell
Copy-Item .env.example .env
```

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `WYB_DB_PATH` | `backend/data/watchyourbody.db` | Путь к файлу SQLite |
| `WYB_PUBLIC_URL` | определяется по запросу | Публичный адрес для ссылок в письмах и проверки Origin |
| `WYB_ALLOWED_HOSTS` | из `WYB_PUBLIC_URL` / localhost | Разрешённые Host через запятую |
| `WYB_TRUST_PROXY` | `false` | Доверять `X-Forwarded-*` (только за своим reverse-proxy) |
| `WYB_SESSION_DAYS` | `30` | Срок жизни сессии |
| `WYB_SECURE_COOKIES` | авто по схеме/`PUBLIC_URL` | Принудительно включить/выключить Secure-cookie |
| `WYB_ENABLE_DOCS` | `false` | Открыть `/docs` и `/openapi.json` вне development |
| `WYB_MAX_UPLOAD_MB` | `15` | Максимальный размер PDF |
| `WYB_INVITE_CODE` | пусто | Если задан, регистрация требует этот код |
| `WYB_FRONTEND_DIR` | `frontend` | Папка со статикой фронтенда |
| `WYB_DEV_MODE` | `false` | Локальный режим: письма не отправляются, после регистрации сразу вход; ссылки сброса пароля возвращаются в API |
| `SMTP_HOST` / `SMTP_PORT` | пусто / `587` | SMTP-сервер для писем |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | пусто | Логин и пароль приложения |
| `SMTP_FROM` | = логин | Адрес отправителя |
| `SMTP_STARTTLS` / `SMTP_SSL` | `true` / `false` | Способ подключения к SMTP |
| `VAPID_PUBLIC_KEY` | пусто | Публичный ключ Web Push |
| `VAPID_PRIVATE_KEY_PATH` | `backend/data/vapid_private.pem` | Приватный ключ Web Push |
| `VAPID_SUBJECT` | `mailto:admin@example.com` | Контакт для push-сервисов |
| `WYB_TIMEZONE` | `Europe/Moscow` | Часовой пояс напоминаний и тренировок |
| `WYB_NOTIFICATIONS_ENABLED` | `true` | Включить фоновые напоминания |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Брокер и backend Celery |
| `CELERY_TASK_ALWAYS_EAGER` | `false` | Обрабатывать PDF синхронно, без Redis/воркера |
| `WYB_UPLOAD_DIR` | `backend/data/uploads` | Временные PDF до обработки |
| `WYB_BACKUP_DIR` | `<папка БД>/backups` | Куда складывать сжатые бэкапы SQLite |
| `WYB_BACKUP_KEEP` | `7` | Сколько последних бэкапов хранить |
| `CLAMAV_HOST` / `CLAMAV_PORT` | пусто / `3310` | Адрес clamd; пусто = проверка пропускается |
| `CLAMAV_TIMEOUT` | `20` | Таймаут обращения к ClamAV |

### Бэкапы

Одна команда создаёт сжатый консистентный бэкап SQLite (безопасно при работающем приложении):

```powershell
python run.py backup
python run.py backup --keep 14 --dir D:\backups\watchyourbody
```

- копия делается через SQLite online backup, проверяется `PRAGMA integrity_check` и сжимается gzip;
- рядом с `*.db.gz` пишется JSON-манифест с SHA-256;
- старые копии автоматически удаляются по `WYB_BACKUP_KEEP` (по умолчанию 7);
- перед созданием проверяется свободное место; при нехватке сначала удаляются старые копии.

Для ежедневного бэкапа на сервере достаточно cron/systemd-таймера, например:

```bash
17 4 * * * cd /opt/WatchYourBody && backend/.venv/bin/python run.py backup >> /var/log/wyb-backup.log 2>&1
```

Восстановление: остановить приложение, распаковать нужный `*.db.gz`, открыть распакованный файл через `sqlite3` и убедиться, что данные на месте, затем заменить `WYB_DB_PATH` (старый файл сохранить). Папку с медиа чатов (`WYB_CHAT_MEDIA_DIR`) бэкапьте отдельно — она лежит вне SQLite.

### Уведомления (Web Push)

Сгенерируйте VAPID-ключи:

```powershell
cd backend
python scripts/generate_vapid_keys.py
```

Скрипт создаст `backend/data/vapid_private.pem` и выведет `VAPID_PUBLIC_KEY`. Добавьте в `.env`:

```env
VAPID_PUBLIC_KEY=...
VAPID_PRIVATE_KEY_PATH=backend/data/vapid_private.pem
VAPID_SUBJECT=mailto:you@example.com
WYB_TIMEZONE=Europe/Moscow
```

Затем в **Профиль → Уведомления** нажмите «Включить push», отметьте события и нажмите «Тест».

Ограничения браузеров:
- ПК и Android: Chrome/Edge/Firefox поддерживают Web Push.
- iPhone/iPad: нужен Safari 16.4+ и установка сайта на экран «Домой»; в обычной вкладке push на iOS недоступен.
- Нужен HTTPS (кроме localhost).
- В России доставка push зависит от push-сервиса браузера; если она не работает, остаются in-app уведомления и email.

Что приходит:

- друг загрузил новый отчёт;
- больше недели без отчётов — напоминание потренироваться;
- больше двух недель и заданы цели — напоминание о целях;
- в выбранные дни недели в указанное время (по умолчанию 09:00) — напоминание о тренировке.

Фоновый планировщик работает раз в минуту внутри веб-процесса; повторные напоминания не дублируются благодаря таблице `notification_log`.

### Почта и подтверждение адреса

После регистрации аккаунт неактивен, пока пользователь не перейдёт по ссылке из письма. Настройте SMTP:

```env
WYB_PUBLIC_URL=https://<ваш-домен>
SMTP_HOST=smtp.yandex.ru
SMTP_PORT=465
SMTP_SSL=true
SMTP_STARTTLS=false
SMTP_USERNAME=you@yandex.ru
SMTP_PASSWORD=пароль-приложения
SMTP_FROM=WatchYourBody <you@yandex.ru>
```

Для Яндекс.Почты, Mail.ru и Gmail нужен «пароль приложения», а не обычный пароль от аккаунта. Порт 587 обычно работает с `SMTP_STARTTLS=true`, порт 465 — с `SMTP_SSL=true`.

Если SMTP не настроен, письмо не уйдёт. Для локальной разработки включите `WYB_DEV_MODE=true`: письма не отправляются вообще, а после регистрации аккаунт сразу считается подтверждённым и вы входите в него. Ссылки для сброса пароля по-прежнему возвращаются в ответе API и появляются в интерфейсе. В продакшене эту опцию держите выключенной.

### Администратор

Первый администратор создаётся из консоли:

```powershell
cd backend
python scripts/create_user.py --email you@example.com --name "Ваше имя" --admin
```

Существующему пользователю права можно выдать так:

```powershell
python scripts/make_admin.py --email you@example.com
```

Опасные действия требуют интерактивного подтверждения (ввод фразы) и не запускаются из веб-процесса или cron. На сервере каталог `backend/scripts` должен быть доступен только оператору (`chmod 700`), а `.env` — только владельцу (`chmod 600`).

После входа в меню пользователя появится **«Админ-панель»**. Журнал входов также доступен из консоли:

```powershell
python scripts/show_logins.py --limit 50
```

### Celery, Redis и ClamAV

- Веб-процесс кладёт PDF во временную папку и ставит задачу в Redis.
- Celery-воркер забирает задачу, проверяет файл через ClamAV (если задан `CLAMAV_HOST`), парсит PDF и записывает результат в SQLite.
- Прогресс задачи отдаётся фронтенду через `/api/pdf-jobs/{id}`.
- Если `CLAMAV_HOST` пуст, проверка пропускается с предупреждением в логе (допустимо только для разработки).

## Импорт отчёта

Через интерфейс: **Импорт → Выбрать файл / перетащить PDF**.

Или через API (после входа):

```bash
curl -c cookies.txt -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"..."}' \
  http://127.0.0.1:8000/api/auth/login

curl -b cookies.txt -F "file=@inbody.pdf;type=application/pdf" \
  http://127.0.0.1:8000/api/measurements/upload
```

Парсер поддерживает отчёты InBody. Он специально устойчив к «битой» кириллице в шрифтах PDF: числовые значения и их координаты читаются даже тогда, когда подписи извлекаются как `?????`. Если отчёт другого формата и основные поля не нашлись, API вернёт понятную ошибку `422`.

## API

| Метод | Путь | Описание |
| --- | --- | --- |
| `GET` | `/api/health` | Проверка живости (алиас: `/health`) |
| `GET` | `/api/auth/session` | Текущий пользователь или `null` |
| `GET` | `/api/auth/providers` | Какие способы входа настроены |
| `POST` | `/api/auth/register` | Регистрация по почте |
| `POST` | `/api/auth/login` | Вход по почте |
| `POST` | `/api/auth/logout` | Выход |
| `POST` | `/api/auth/verify-email` | Подтвердить почту по токену из письма |
| `POST` | `/api/auth/resend-verification` | Отправить письмо подтверждения ещё раз |
| `POST` | `/api/auth/forgot-password` | Запросить сброс пароля |
| `POST` | `/api/auth/reset-password` | Установить новый пароль по токену |
| `GET` | `/api/measurements` | Все измерения пользователя, новые сверху |
| `GET` | `/api/measurements/{id}` | Одно измерение |
| `POST` | `/api/measurements/upload` | Загрузка PDF (`multipart/form-data`, поле `file`); возвращает `202` и `job_id` |
| `GET` | `/api/pdf-jobs/{id}` | Статус фоновой обработки PDF |
| `DELETE` | `/api/measurements/{id}` | Удалить измерение |
| `GET` | `/api/export/measurements.csv` | Экспорт истории в CSV |
| `GET` | `/api/export/measurements.json` | Экспорт истории в JSON |
| `PATCH` | `/api/profile` | Изменить почту и/или пол |
| `POST` | `/api/profile/avatar` | Загрузить аватар (JPG/PNG/WebP до 15 МБ) |
| `GET` | `/api/friends` | Список друзей |
| `GET` | `/api/friends/requests` | Входящие и исходящие заявки |
| `POST` | `/api/friends/requests` | Заявка по почте или коду друга |
| `POST` | `/api/friends/requests/{id}/accept` | Принять заявку |
| `POST` | `/api/friends/requests/{id}/decline` | Отклонить заявку |
| `DELETE` | `/api/friends/{id}` | Удалить друга |
| `GET` | `/api/friends/{id}/progress` | Основные показатели друга |
| `GET` | `/api/chats/conversations` | Список чатов |
| `POST` | `/api/chats/conversations` | Открыть/создать чат с другом |
| `GET` | `/api/chats/conversations/{id}/messages` | Сообщения чата |
| `POST` | `/api/chats/conversations/{id}/messages` | Отправить текст |
| `POST` | `/api/chats/conversations/{id}/media` | Отправить фото или видео |
| `GET` | `/api/chats/media/{id}` | Получить вложение (только участнику чата) |
| `GET` | `/api/admin/users` | Поиск пользователей (админ) |
| `GET` | `/api/admin/users/{id}` | Детали, сессии и входы пользователя (админ) |
| `POST` | `/api/admin/users/{id}/reset-password` | Отправить ссылку сброса пароля (админ) |
| `POST` | `/api/admin/users/{id}/logout-all` | Завершить все сессии (админ) |
| `PATCH` | `/api/admin/users/{id}/admin` | Выдать/снять права администратора (админ) |
| `GET` | `/api/admin/logins` | Журнал входов (админ) |

Swagger-документация доступна на `/docs` при запущенном сервере в dev-режиме или при `WYB_ENABLE_DOCS=true`.

## Тесты

```powershell
cd backend
pip install -r requirements-dev.txt
python -m pytest -q

# Интеграционный тест на реальном PDF:
$env:WYB_SAMPLE_PDF="C:\path\to\inbody.pdf"
python -m pytest -q
```

## Структура проекта

```
WatchYourBody/
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI + статика
│   │   ├── db.py           # SQLite: схема, миграции, запросы
│   │   ├── api/            # HTTP-роутеры /api/*
│   │   │   ├── admin.py    # /api/admin/*
│   │   │   ├── auth.py     # /api/auth/*
│   │   │   ├── chat.py     # /api/chats/*
│   │   │   ├── friends.py  # /api/friends/*
│   │   │   ├── measurements.py  # измерения, экспорт, PDF-задачи
│   │   │   ├── profile.py  # /api/profile
│   │   │   └── schemas.py  # Pydantic-модели
│   │   ├── core/           # настройки и общая инфраструктура
│   │   │   ├── auth.py     # хеши, сессии, cookie, подтверждение почты
│   │   │   ├── config.py   # настройки из .env
│   │   │   ├── middleware.py
│   │   │   └── rate_limit.py
│   │   ├── services/       # прикладные сервисы
│   │   │   ├── antivirus.py    # ClamAV
│   │   │   ├── chat_media.py   # проверка и хранение фото/видео
│   │   │   ├── chat_realtime.py
│   │   │   ├── mailer.py       # отправка писем через SMTP
│   │   │   ├── pdf_jobs.py     # фоновая обработка PDF
│   │   │   └── pdf_parser.py   # разбор отчётов InBody
│   │   └── worker/         # Celery
│   │       ├── celery_app.py   # Celery + Redis
│   │       └── tasks.py        # Celery-задача
│   ├── scripts/           # операторские CLI
│   ├── tests/
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   ├── assets/            # SVG-схемы тела и лицензии
│   ├── index.html
│   ├── styles.css
│   ├── src/
│   │   ├── core/          # api, dom, format, realtime, settings, types
│   │   ├── ui/            # chart, components, emoji, icons, metrics
│   │   ├── views/         # экраны приложения
│   │   └── main.ts        # точка входа и клиентский роутинг
│   └── dist/              # собранный JS
├── deploy/pythonanywhere/ # WSGI-вход
├── tools/redis/           # локальный Redis для Windows
├── artifacts/             # архивы и бэкапы
├── docker-compose.yml     # Redis + ClamAV
├── Dockerfile             # образ для Hostless
├── hostless.yaml          # конфиг Hostless.cloud
├── run.py                 # единая точка сборки/запуска
├── .env.example
└── README.md
```

## Хостинг

- **Hostless.cloud** — готовая конфигурация: [HOSTLESS.md](HOSTLESS.md) (`Dockerfile`, `hostless.yaml`).
- **VPS / собственный сервер** — [HOSTING.md](HOSTING.md).

Коротко: для Celery-воркера, Redis и ClamAV нужен сервер с постоянным диском и фоновыми процессами. На Hostless приложение уже собирается через Docker, а SQLite живёт на прикреплённом диске `/data`. Бесплатные PaaS обычно либо засыпают, либо теряют SQLite, либо не дают воркер и исходящий SMTP. Для запуска без фоновых процессов можно включить `CELERY_TASK_ALWAYS_EAGER=true`.

## Атрибуция

- Схемы тела: на основе [react-native-body-highlighter](https://github.com/vchiem/react-native-body-highlighter) © ELABBASSI Hicham, лицензия MIT. Текст лицензии: `frontend/assets/REACT-NATIVE-BODY-HIGHLIGHTER-LICENSE.txt`.
- Иконки и остальная графика нарисованы для этого проекта.

## Чек-лист перед публикацией

- [ ] `WYB_PUBLIC_URL=https://<ваш-домен>`.
- [ ] `WYB_ALLOWED_HOSTS`, если приложение должно отвечать ещё на каком-то домене.
- [ ] `WYB_TRUST_PROXY=true` только если перед приложением стоит ваш nginx/прокси.
- [ ] `WYB_INVITE_CODE` задан, если регистрация не должна быть открытой.
- [ ] SMTP настроен, письма подтверждения реально доходят.
- [ ] `WYB_DEV_MODE=false` и `WYB_ENABLE_DOCS=false`.
- [ ] HTTPS включён, HTTP перенаправляется на HTTPS.
- [ ] `.env` доступен только владельцу (`chmod 600`), `backend/data` — `700`.
- [ ] Настроен бэкап SQLite или регулярный экспорт CSV/JSON.
- [ ] Выполнены `python -m pytest -q` и `npm run build`.

## Приватность и ограничения

- Приложение не использует стороннюю аналитику; письма уходят только через ваш SMTP-сервер.
- PDF обрабатывается на вашем сервере; данные хранятся в SQLite и изолированы по аккаунтам.
- Друзьям показываются только основные показатели, а не сегменты тела и не полная история состава.
- Это трекер, а не медицинское приложение: показатели InBody могут иметь погрешность, не используйте их для диагностики.
- Для публичного сервиса стоит дополнительно добавить капчу на регистрацию и сброс пароля; пригласительный код и rate limiting уже закрывают основные риски. Подробный отчёт — в [SECURITY.md](SECURITY.md).
