# WatchYourBody

Личный трекер состава тела: загружаете PDF-отчёт InBody из зала, приложение распознаёт показатели, складывает их в SQLite и показывает динамику на графиках и интерактивной карте тела.

Интерфейс минималистичный, адаптивный, с тёмной и светлой темами. Можно вести дневник вдвоём: у каждого аккаунта свои данные, а друзьям видны только основные показатели.

## Возможности

- **Импорт PDF InBody** (в том числе отчёты DDX Fitness): вес, мышцы, жир, вода, белок, кости, висцеральный жир, ИМТ, обмен веществ, норма калорий, идеальный вес, оценка InBody и сегменты рук/ног/туловища. Из документа читаются имя, возраст и пол; если пол расходится с профилем, приложение сначала показывает подтверждение с данными отчёта.
- **Обзор** последнего измерения, дельты к предыдущему, состав тела и история.
- **Графики** по 10 показателям с переключением периода (всё время / 6 месяцев / 1 год).
- **Тело** — интерактивная схема: мужская или женская фигура в зависимости от пола в профиле, переключение «мышцы / жир», выбор сегмента, процент нормы, нормальный вес в кг и явная шкала «ниже / норма / выше».
- **Профиль** — смена аватара, почты и пола; пол влияет на схему тела.
- **Аккаунты**: регистрация по почте с подтверждением адреса письмом. У каждого пользователя изолированные данные.
- **Друзья**: заявки по почте или коду, просмотр прогресса друга. Другу видны только основные показатели — вес, мышцы, жир, висцеральный жир, ИМТ и оценка InBody, без сегментов и остальных деталей.
- **Повторная загрузка** отчёта за ту же дату обновляет запись, а не создаёт дубликат.
- **Экспорт CSV / JSON** для бэкапа или Excel.
- **Тёмная/светлая тема**, запоминается в браузере.

## Стек

| Слой | Технологии |
| --- | --- |
| Frontend | HTML, CSS, TypeScript (без фреймворка, компиляция через `tsc`) |
| Backend | Python 3.12+, FastAPI, pdfplumber, Pillow |
| База данных | SQLite (стандартный модуль `sqlite3`, без ORM) |
| Авторизация | Сессии в HttpOnly cookie, scrypt-хеши, подтверждение почты по ссылке |

## Быстрый старт

Нужны Python 3.12+ и Node.js 20+ (Node нужен только для сборки фронтенда).

```powershell
# 1. Зависимости бэкенда
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Сборка фронтенда
cd ..\frontend
npm install
npm run build

# 3. Запуск
cd ..\backend
python -m uvicorn app.main:app --reload --port 8000
```

Откройте <http://127.0.0.1:8000>, зарегистрируйтесь по почте и загрузите PDF. Готовый скомпилированный JS уже лежит в `frontend/dist`; после правок TypeScript выполните `npm run build` заново.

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
| `WYB_DEV_MODE` | `false` | Показывать ссылку подтверждения в API вместо письма (только локально) |
| `SMTP_HOST` / `SMTP_PORT` | пусто / `587` | SMTP-сервер для писем |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | пусто | Логин и пароль приложения |
| `SMTP_FROM` | = логин | Адрес отправителя |
| `SMTP_STARTTLS` / `SMTP_SSL` | `true` / `false` | Способ подключения к SMTP |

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

Если SMTP не настроен, письмо не уйдёт. Для локальной разработки можно включить `WYB_DEV_MODE=true`: ссылка подтверждения вернётся в ответе API и появится в интерфейсе. В продакшене эту опцию держите выключенной.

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
| `GET` | `/api/health` | Проверка живости |
| `GET` | `/api/auth/session` | Текущий пользователь или `null` |
| `GET` | `/api/auth/providers` | Какие способы входа настроены |
| `POST` | `/api/auth/register` | Регистрация по почте |
| `POST` | `/api/auth/login` | Вход по почте |
| `POST` | `/api/auth/logout` | Выход |
| `POST` | `/api/auth/verify-email` | Подтвердить почту по токену из письма |
| `POST` | `/api/auth/resend-verification` | Отправить письмо подтверждения ещё раз |
| `GET` | `/api/measurements` | Все измерения пользователя, новые сверху |
| `GET` | `/api/measurements/{id}` | Одно измерение |
| `POST` | `/api/measurements/upload` | Загрузка PDF (`multipart/form-data`, поле `file`) |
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

Swagger-документация доступна на `/docs` при запущенном сервере.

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
│   │   ├── api.py          # измерения и экспорт
│   │   ├── auth.py         # хеши, сессии, cookie, подтверждение почты
│   │   ├── auth_api.py     # /api/auth/*
│   │   ├── friends_api.py  # /api/friends/*
│   │   ├── config.py       # настройки из .env
│   │   ├── db.py           # SQLite: схема, миграции, запросы
│   │   ├── mailer.py       # отправка писем через SMTP
│   │   ├── main.py         # FastAPI + статика
│   │   ├── pdf_parser.py   # разбор отчётов InBody
│   │   ├── profile_api.py  # /api/profile
│   │   └── schemas.py      # Pydantic-модели
│   ├── tests/
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   ├── index.html
│   ├── styles.css
│   ├── src/                # TypeScript
│   └── dist/               # собранный JS
├── deploy/pythonanywhere/  # WSGI-вход для бесплатного хостинга
├── .env.example
├── HOSTING.md              # как захостить бесплатно
└── README.md
```

## Хостинг

Подробный разбор бесплатных вариантов и пошаговая инструкция для PythonAnywhere — в [HOSTING.md](HOSTING.md).

Коротко: для «всегда онлайн + SQLite без потери данных + без банковской карты» лучше всего подходит **PythonAnywhere Free** с WSGI-адаптером. Render/Vercel/Koyeb/HF Spaces либо засыпают, либо теряют SQLite-файл при перезапуске.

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
