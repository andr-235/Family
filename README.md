# Family

Семейный проект на Python.

## PostgreSQL для разработки

В Docker работает только база. FastAPI запускается локально из `.venv`, миграции Alembic запускаются отдельно.

Если `.env` ещё нет, скопируй `.env.example` и задай `POSTGRES_DB`, `POSTGRES_USER` и `POSTGRES_PASSWORD`. Порт по умолчанию: `127.0.0.1:55432`; его можно переопределить через `POSTGRES_PORT`.

```powershell
docker compose up -d --wait db
docker compose down
```

Данные хранятся в именованном томе `pgdata`. Обычный `down` сохраняет базу; `down -v` удаляет том вместе с данными.

Чтобы применить миграции к запущенной базе, выполни `task db:migrate`.
Команда `uv run --locked alembic upgrade head --sql` покажет SQL без подключения.
Проверить текущую ревизию базы: `uv run --locked alembic current`.

Перед запуском API заполни в `.env` обязательные `AUTH_SESSION_TTL_HOURS`,
`LOG_LEVEL` и `INVITATION_PUBLIC_ORIGIN`. У них нет значений по умолчанию.

## Вход

После `task db:up` и `task db:migrate` запусти API через `task api:run`.
Первого владельца создай после миграций, в интерактивном терминале:

```powershell
uv run --locked python -m app.cli create-owner
```

Команда запросит логин, пароль и его подтверждение. Используй длинный уникальный
пароль. Повторный запуск не меняет существующие аккаунты.

`POST /api/v1/auth/login` возвращает токен, `GET /api/v1/me` с
`Authorization: Bearer <token>` возвращает свой аккаунт. Чтобы поменять срок
новых сессий, задай `AUTH_SESSION_TTL_HOURS` в `.env`
(целое число часов, не меньше 1, например `24`) и перезапусти API.
Новый срок применяется к новым сессиям.

## Приглашения

Ссылку выдаёт только владелец, токен действует 24 часа. Адрес интерфейса
задаётся через `INVITATION_PUBLIC_ORIGIN` в `.env`: схема, домен и порт, без
пути (например, `http://localhost:5173` для разработки). Пока интерфейса нет, возьми токен после `#token=` и передай
его в JSON запроса `POST /api/v1/invitations/accept`.

## CORS

Если браузерный интерфейс запущен на другом адресе, добавь его origin в `.env`:

```dotenv
CORS_ALLOWED_ORIGINS='["http://localhost:5173","http://127.0.0.1:5173"]'
```

Это JSON-массив адресов со схемой и портом, без пути и завершающего `/`.
Пустой список отключает межсайтовый доступ из браузера. После правки перезапусти API.

## Проверки GitHub

В CI три независимые задачи: Python (Ruff, быстрые тесты и импорт приложения), Docker Compose (проверка конфигурации без запуска) и PostgreSQL integration (миграции и проверка приглашений на временной базе PostgreSQL 17).
Они запускаются для PR в `main` и после изменений в `main`. Реальные пароли и локальный `.env` для CI не нужны.
Быстрые тесты без базы: `uv run --locked python -m unittest discover -s tests/unit -v`.

## Стиль Python

Правила Ruff в `pyproject.toml`: 4 пробела, 88 символов в строке и сортировка импортов. Ruff установлен только для разработки. Локально и в CI используем одну версию из `uv.lock`.

```powershell
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Чтобы применить форматирование, убери `--check` из последней команды.
