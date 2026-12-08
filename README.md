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

## Вход

После `task db:up` и `task db:migrate` запусти API через `task api:run`.
Ручка `POST /api/v1/auth/login` принимает существующий аккаунт. Команды
первого создания владельца пока нет. Для локальной разработки сессия живёт
24 часа. Чтобы поменять срок, задай `AUTH_SESSION_TTL_HOURS` в `.env`
(целое число часов, не меньше 1) и перезапусти API. Если переменная не
задана, используется 24 часа. Новый срок применяется к новым сессиям.

## Проверки GitHub

В CI две независимые задачи: Python (Ruff, проверка `uv.lock` и импорт приложения) и Docker Compose (валидация конфигурации без запуска контейнеров). Проверки запускаются для PR в `main` и после изменений в `main`. Реальные пароли и локальный `.env` для CI не нужны.

## Стиль Python

Правила Ruff в `pyproject.toml`: 4 пробела, 88 символов в строке и сортировка импортов. Ruff установлен только для разработки. Локально и в CI используем одну версию из `uv.lock`.

```powershell
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Чтобы применить форматирование, убери `--check` из последней команды.
