# WatchYourBody

Личный трекер состава тела: загружаете PDF-отчёт InBody из зала, приложение распознаёт показатели, складывает их в SQLite и показывает динамику на графиках и интерактивной карте тела.

Интерфейс минималистичный, адаптивный, с тёмной и светлой темами. Можно вести дневник вдвоём: у каждого аккаунта свои данные, а друзьям видны только основные показатели.

## Возможности

- **Импорт PDF InBody** (в том числе отчёты DDX Fitness): вес, мышцы, жир, вода, белок, кости, висцеральный жир, ИМТ, обмен веществ, норма калорий, идеальный вес, оценка InBody и сегменты рук/ног/туловища.
- **Обзор** последнего измерения, дельты к предыдущему, состав тела и история.
- **Графики** по 10 показателям с переключением периода (всё время / 6 месяцев / 1 год).
- **Тело** — интерактивная схема: переключение «мышцы / жир», выбор сегмента, процент нормы, нормальный вес в кг и явная шкала «ниже / норма / выше».
- **Аккаунты**: вход по почте и паролю, через Google или VK ID. У каждого пользователя изолированные данные.
- **Друзья**: заявки по почте или коду, просмотр прогресса друга. Другу видны только основные показатели — вес, мышцы, жир, висцеральный жир, ИМТ и оценка InBody, без сегментов и остальных деталей.
- **Повторная загрузка** отчёта за ту же дату обновляет запись, а не создаёт дубликат.
- **Экспорт CSV / JSON** для бэкапа или Excel.
- **Тёмная/светлая тема**, запоминается в браузере.

## Стек

| Слой | Технологии |
| --- | --- |
| Frontend | HTML, CSS, TypeScript (без фреймворка, компиляция через `tsc`) |
| Backend | Python 3.12+, FastAPI, pdfplumber, httpx |
| База данных | SQLite (стандартный модуль `sqlite3`, без ORM) |
| Авторизация | Сессии в HttpOnly cookie, scrypt-хеши, OAuth 2.0 (Google, VK ID) |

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
| `WYB_PUBLIC_URL` | определяется по запросу | Публичный адрес для OAuth-redirect'ов |
| `WYB_SESSION_DAYS` | `30` | Срок жизни сессии |
| `WYB_SECURE_COOKIES` | авто по схеме | Принудительно включить/выключить Secure-cookie |
| `WYB_MAX_UPLOAD_MB` | `15` | Максимальный размер PDF |
| `WYB_INVITE_CODE` | пусто | Если задан, регистрация требует этот код |
| `WYB_FRONTEND_DIR` | `frontend` | Папка со статикой фронтенда |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | пусто | Вход через Google |
| `VK_CLIENT_ID` / `VK_CLIENT_SECRET` | пусто | Вход через VK ID |

Без OAuth-ключей приложение полностью работает: остаётся вход по почте и паролю.

### Вход через Google и VK ID

1. Укажите `WYB_PUBLIC_URL` (например, `https://username.pythonanywhere.com`).
2. **Google:** создайте OAuth-клиент типа «Web application» в [Google Cloud Console](https://console.cloud.google.com/apis/credentials) и добавьте redirect URI:
   `https://<ваш-домен>/api/auth/oauth/google/callback`
3. **VK ID:** создайте веб-приложение в [VK ID](https://id.vk.ru/) и добавьте redirect URL:
   `https://<ваш-домен>/api/auth/oauth/vk/callback`
   Приложению нужны доступы к почте и базовому профилю. PKCE бэкенд генерирует сам.
4. Пропишите ключи в `.env` и перезапустите приложение.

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
| `GET` | `/api/auth/oauth/{provider}/start` | Начать вход через `google` или `vk` |
| `GET` | `/api/auth/oauth/{provider}/callback` | OAuth-callback |
| `GET` | `/api/measurements` | Все измерения пользователя, новые сверху |
| `GET` | `/api/measurements/{id}` | Одно измерение |
| `POST` | `/api/measurements/upload` | Загрузка PDF (`multipart/form-data`, поле `file`) |
| `DELETE` | `/api/measurements/{id}` | Удалить измерение |
| `GET` | `/api/export/measurements.csv` | Экспорт истории в CSV |
| `GET` | `/api/export/measurements.json` | Экспорт истории в JSON |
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
│   │   ├── auth.py         # хеши, сессии, cookie, OAuth
│   │   ├── auth_api.py     # /api/auth/*
│   │   ├── friends_api.py  # /api/friends/*
│   │   ├── config.py       # настройки из .env
│   │   ├── db.py           # SQLite: схема, миграции, запросы
│   │   ├── main.py         # FastAPI + статика
│   │   ├── pdf_parser.py   # разбор отчётов InBody
│   │   └── schemas.py      # Pydantic-модели
│   ├── tests/
│   └── requirements.txt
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

## Приватность и ограничения

- Приложение не использует стороннюю аналитику. OAuth-вход обращается только к Google или VK.
- PDF обрабатывается на вашем сервере; данные хранятся в SQLite и изолированы по аккаунтам.
- Друзьям показываются только основные показатели, а не сегменты тела и не полная история состава.
- Это трекер, а не медицинское приложение: показатели InBody могут иметь погрешность, не используйте их для диагностики.
- Регистрация по почте не подтверждает адрес через письмо; для личного/семейного использования это нормально, для публичного сервиса стоит добавить подтверждение почты и rate limiting.
