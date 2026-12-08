# Локальный запуск Family в Docker

На Windows запусти Docker Desktop. Вся система (фронтенд, API и PostgreSQL) работает локально. Открывается только [Family](http://127.0.0.1:8087); у API и базы нет отдельных портов на хосте. С другого устройства этот адрес не откроется.

В локальном `.env` укажи `INVITATION_PUBLIC_ORIGIN=http://127.0.0.1:8087`, без завершающего слеша. Остальные параметры берутся из того же файла. Если Family уже запускался в Docker из этой папки, останутся прежние тома базы и фотографий.

## Запуск

Если база новая или появились миграции, сначала выполни из корня проекта:

```powershell
docker compose -f compose.yaml -f compose.private.yaml run --build --rm api alembic upgrade head
```

Дальше:

```powershell
task local:up
curl.exe --fail http://127.0.0.1:8087/health
```

Войди существующим аккаунтом. Если база пустая, первый владелец создаётся командой:

```powershell
docker compose -f compose.yaml -f compose.private.yaml exec api python -m app.cli create-owner
```

Остановить Family без удаления данных: `task local:stop`.
