import argparse
import json
import os
import re
import sys
import tarfile
from datetime import UTC, datetime
from hashlib import file_digest
from pathlib import Path
from subprocess import DEVNULL, PIPE, run
from typing import BinaryIO
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD_FILES = ("db.dump", "media.tar")
PROJECT = re.compile(r"[a-z0-9][a-z0-9_-]*\Z")
MEDIA_NAME = re.compile(r"photos/[0-9a-f]{32}\Z")

PG = 'export PGPASSWORD="$POSTGRES_PASSWORD"; '
PSQL = 'psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
NO_CLIENTS = (
    "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
    "AND backend_type='client backend' AND pid<>pg_backend_pid()"
)
ORIGINALS = (
    "SELECT replace(photo.storage_key::text, '-', ''), photo.size_bytes "
    "FROM post_photos AS photo JOIN posts ON posts.id = photo.post_id "
    "WHERE posts.deleted_at IS NULL "
    "UNION ALL SELECT replace(video_key::text, '-', ''), video_size_bytes "
    "FROM posts WHERE video_key IS NOT NULL AND deleted_at IS NULL"
)

CHAT_TABLE_EXISTS = "SELECT to_regclass('chat_message_attachments') IS NOT NULL"
CHAT_ORIGINALS = (
    " UNION ALL SELECT replace(attachment.storage_key::text, '-', ''), "
    "attachment.size_bytes "
    "FROM chat_message_attachments AS attachment "
    "JOIN chat_messages AS message ON message.id = attachment.message_id "
    "WHERE message.deleted_at IS NULL"
)


class BackupError(Exception):
    pass


def docker(
    *args: str,
    input_file: BinaryIO | None = None,
    output_file: BinaryIO | None = None,
) -> str:
    result = run(
        ["docker", *args],
        stdin=input_file if input_file is not None else DEVNULL,
        stdout=output_file if output_file is not None else PIPE,
        stderr=DEVNULL,
        check=False,
    )
    if result.returncode:
        # Docker/PG diagnostics may contain private details. Don't echo child output.
        raise BackupError(f"Docker: {args[0]} завершился с кодом {result.returncode}.")
    return result.stdout.decode("utf-8").strip() if output_file is None else ""


def validate_local_engine() -> None:
    configured = os.environ.get("DOCKER_HOST")
    endpoint = docker(
        "context",
        "inspect",
        docker("context", "show"),
        "--format",
        "{{.Endpoints.docker.Host}}",
    )
    if not endpoint.startswith(("unix://", "npipe://")) or (
        configured and not configured.startswith(("unix://", "npipe://"))
    ):
        raise BackupError("Можно использовать только локальный Docker.")


def find_container(project: str, service: str) -> str:
    rows = docker(
        "ps",
        "-aq",
        "--no-trunc",
        "--filter",
        f"label=com.docker.compose.project={project}",
        "--filter",
        f"label=com.docker.compose.service={service}",
        "--filter",
        "label=com.docker.compose.oneoff=False",
    ).splitlines()
    if len(rows) != 1:
        raise BackupError(f"В проекте {project} нужен ровно один контейнер {service}.")
    return rows[0]


def inspect(container: str, field: str) -> str:
    return docker("container", "inspect", "--format", field, container)


def volume_for(container: str, destination: str, project: str, label: str) -> str:
    mounts = json.loads(inspect(container, "{{json .Mounts}}"))
    found = [m for m in mounts if m["Destination"] == destination]
    if len(found) != 1 or found[0]["Type"] != "volume":
        raise BackupError(f"Не найден штатный том {label}.")
    volume = found[0]["Name"]
    labels = json.loads(
        docker("volume", "inspect", "--format", "{{json .Labels}}", volume)
    )
    if not labels or (
        labels.get("com.docker.compose.project") != project
        or labels.get("com.docker.compose.volume") != label
    ):
        raise BackupError(f"Том {label} принадлежит не этому Compose-проекту.")
    return volume


def require_private_db(db: str) -> None:
    if json.loads(inspect(db, "{{json .HostConfig.PortBindings}}")):
        raise BackupError(
            "PostgreSQL опубликован на хосте. Сначала запусти task local:up."
        )
    if inspect(db, "{{.State.Health.Status}}") != "healthy":
        raise BackupError("Контейнер PostgreSQL должен быть запущен и готов.")


def require_quiet(db: str, media: str, database: str) -> None:
    for volume, allowed in ((media, set()), (database, {db})):
        mounted = set(
            docker(
                "ps", "-q", "--no-trunc", "--filter", f"volume={volume}"
            ).splitlines()
        )
        if mounted - allowed:
            raise BackupError(
                "Другой запущенный контейнер всё ещё использует том Family."
            )
    if (
        docker("exec", db, "sh", "-ec", PG + PSQL + ' -Atc "$1"', "sh", NO_CLIENTS)
        != "0"
    ):
        raise BackupError("К PostgreSQL всё ещё подключён внешний клиент.")


def check_media(path: Path) -> dict[str, int]:
    files: dict[str, int] = {}
    root_found = False
    with tarfile.open(path, "r:") as archive:
        for member in archive:
            name = member.name.removeprefix("./")
            if member.isdir() and name.rstrip("/") == "photos" and not root_found:
                root_found = True
                continue
            if (
                member.type not in {tarfile.REGTYPE, tarfile.AREGTYPE}
                or not 1 <= member.size <= 20_000_000
                or MEDIA_NAME.fullmatch(name) is None
                or name in files
            ):
                raise BackupError("Архив содержит неожиданный путь или тип файла.")
            files[name] = member.size
    if not root_found:
        raise BackupError("В архиве отсутствует каталог photos.")
    return files


def require_originals(db: str, media: dict[str, int]) -> None:
    query = PG + PSQL + ' -Atc "$1"'
    chat_exists = docker("exec", db, "sh", "-ec", query, "sh", CHAT_TABLE_EXISTS)
    if chat_exists not in {"t", "f"}:
        raise BackupError("Не удалось определить наличие таблиц чата.")
    # Older backups were created before the chat migration.
    originals = ORIGINALS + CHAT_ORIGINALS if chat_exists == "t" else ORIGINALS
    rows = docker("exec", db, "sh", "-ec", query, "sh", originals)
    for row in rows.splitlines():
        key, _, size = row.partition("|")
        if not size.isdecimal() or media.get(f"photos/{key}") != int(size):
            raise BackupError("База ссылается на отсутствующий или неполный оригинал.")


def hashes(folder: Path) -> dict[str, str]:
    result = {}
    for name in PAYLOAD_FILES:
        path = folder / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
            raise BackupError("Файл резервной копии отсутствует или пуст.")
        with path.open("rb") as file:
            result[name] = file_digest(file, "sha256").hexdigest()
    return result


def backup(project: str, folder: Path) -> None:
    validate_local_engine()
    if PROJECT.fullmatch(project) is None:
        raise BackupError("Некорректное имя исходного Compose-проекта.")
    if not folder.is_absolute() or folder.resolve().is_relative_to(ROOT):
        raise BackupError("Укажи абсолютную папку вне репозитория Family.")
    db, api = find_container(project, "db"), find_container(project, "api")
    require_private_db(db)
    database = volume_for(db, "/var/lib/postgresql/data", project, "pgdata")
    media = volume_for(api, "/data", project, "photos")
    image = inspect(db, "{{.Image}}")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)

    was_running = inspect(api, "{{.State.Running}}") == "true"
    try:
        if was_running:
            print("Временно останавливаю API Family.", flush=True)
            docker("stop", "--timeout", "60", api)
        # Uvicorn may re-raise SIGTERM after completing shutdown; SIGKILL is not OK.
        if inspect(api, "{{.State.Status}}:{{.State.ExitCode}}") not in {
            "exited:0",
            "exited:143",
        }:
            raise BackupError("API не завершился штатно. Копия не создана.")
        require_quiet(db, media, database)
        with (folder / "db.dump").open("xb") as file:
            docker(
                "exec",
                db,
                "sh",
                "-ec",
                PG + 'pg_dump -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" '
                "--format=custom --no-owner --no-acl",
                output_file=file,
            )
        with (folder / "media.tar").open("xb") as file:
            docker(
                "run",
                "--rm",
                "--pull",
                "never",
                "--network",
                "none",
                "--mount",
                f"type=volume,source={media},target=/media,readonly",
                image,
                "tar",
                "-cf",
                "-",
                "-C",
                "/media",
                "photos",
                output_file=file,
            )
        require_originals(db, check_media(folder / "media.tar"))
        require_quiet(db, media, database)
    finally:
        if was_running and inspect(api, "{{.State.Running}}") != "true":
            docker("start", api)

    manifest = {
        "version": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "sha256": hashes(folder),
    }
    with (folder / "manifest.json").open("x", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2)
    print(f"Копия сохранена: {folder}")


def verify_backup(folder: Path) -> dict[str, int]:
    manifest_path = folder / "manifest.json"
    if (
        not folder.is_absolute()
        or not manifest_path.is_file()
        or manifest_path.is_symlink()
        or manifest_path.stat().st_size > 8192
    ):
        raise BackupError("Нужна абсолютная папка с завершённой резервной копией.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("version") != 1
        or manifest.get("sha256") != hashes(folder)
    ):
        raise BackupError("Формат или контрольная сумма копии не совпадает.")
    return check_media(folder / "media.tar")


def compose_restore(project: str, env_file: Path) -> tuple[str, ...]:
    return (
        "compose",
        "--project-name",
        project,
        "--env-file",
        str(env_file),
        "-f",
        str(ROOT / "compose.yaml"),
        "-f",
        str(ROOT / "compose.private.yaml"),
        "-f",
        str(ROOT / "compose.restore.yaml"),
    )


def require_unused(project: str) -> None:
    for resource, flag in (("container", "-aq"), ("volume", "-q"), ("network", "-q")):
        if docker(
            resource,
            "ls",
            flag,
            "--filter",
            f"label=com.docker.compose.project={project}",
        ):
            raise BackupError(
                "Изолированное имя уже используется. Восстановление отменено."
            )
    names = {f"{project}_pgdata", f"{project}_photos"}
    if names.intersection(docker("volume", "ls", "--format", "{{.Name}}").splitlines()):
        raise BackupError("Изолированный том уже существует. Восстановление отменено.")
    if (
        f"{project}_default"
        in docker("network", "ls", "--format", "{{.Name}}").splitlines()
    ):
        raise BackupError("Изолированная сеть уже существует. Восстановление отменено.")


def restore(folder: Path, env_file: Path, project: str) -> None:
    if re.fullmatch(r"family-restore-[0-9a-f]{32}", project) is None:
        raise BackupError(
            "Восстановление разрешено только в новый изолированный проект."
        )
    expected_media = verify_backup(folder)
    validate_local_engine()
    require_unused(project)
    print(f"Изолированный проект: {project}", flush=True)
    docker(*compose_restore(project, env_file), "up", "-d", "--wait", "--no-deps", "db")
    db = find_container(project, "db")
    require_private_db(db)
    if inspect(db, "{{.HostConfig.NetworkMode}}") != "none":
        raise BackupError("Восстановление отменено: контейнер не изолирован от сети.")
    database = volume_for(db, "/var/lib/postgresql/data", project, "pgdata")
    if database != f"{project}_pgdata":
        raise BackupError("Восстановление отменено: вместо нового тома указан другой.")
    media = f"{project}_photos"
    if media in docker("volume", "ls", "--format", "{{.Name}}").splitlines():
        raise BackupError("Том исходных файлов уже существует.")
    docker(
        "volume",
        "create",
        "--label",
        f"com.docker.compose.project={project}",
        "--label",
        "com.docker.compose.volume=photos",
        media,
    )
    with (folder / "db.dump").open("rb") as file:
        docker(
            "exec",
            "-i",
            db,
            "sh",
            "-ec",
            PG + 'pg_restore -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" '
            "--single-transaction --exit-on-error --no-owner --no-acl",
            input_file=file,
        )
    require_originals(db, expected_media)
    image = inspect(db, "{{.Image}}")
    with (folder / "media.tar").open("rb") as file:
        docker(
            "run",
            "--rm",
            "-i",
            "--pull",
            "never",
            "--network",
            "none",
            "--mount",
            f"type=volume,source={media},target=/media",
            image,
            "sh",
            "-ec",
            "tar -xf - -C /media && chown -R 10001:10001 /media/photos "
            "&& chmod -R u+rwX,go-rwx /media/photos",
            input_file=file,
        )
    print(
        "Копия восстановлена. Рабочий Family не изменён; "
        "восстановленный API не запускался."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Согласованная копия Family")
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("--folder", type=Path)
    parser.add_argument(
        "--project", default="family", help="только исходный проект backup"
    )
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    options = parser.parse_args()
    folder = options.folder
    if folder is None and (argument := os.environ.get("FAMILY_BACKUP_DIR")):
        folder = Path(argument)
    os.umask(0o077)
    try:
        if options.action == "backup":
            timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%SZ")
            backup(
                options.project, folder or Path.home() / "Family-backups" / timestamp
            )
        else:
            if folder is None:
                raise BackupError("Укажи BACKUP_DIR с завершённой копией.")
            restore(folder, options.env_file.resolve(), f"family-restore-{uuid4().hex}")
    except BackupError as error:
        print(f"Операция отменена: {error}", file=sys.stderr)
        return 1
    except OSError, ValueError, tarfile.TarError, KeyboardInterrupt:
        print(
            "Операция не завершена. Проверь папку, место на диске и Docker. "
            "Существующие копии и тома не удалены.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
