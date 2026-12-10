from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from scripts.family_backup import (
    PG,
    PSQL,
    ROOT,
    BackupError,
    backup,
    compose_restore,
    docker,
    find_container,
    inspect,
    require_unused,
    restore,
    validate_local_engine,
)

SOURCE_ENV = """POSTGRES_DB=family_backup_ci
POSTGRES_USER=family_backup_ci
POSTGRES_PASSWORD=fixture-only-password
AUTH_SESSION_TTL_HOURS=1
INVITATION_PUBLIC_ORIGIN=http://127.0.0.1:8087
LOG_LEVEL=WARNING
"""
PHOTO_KEY = uuid4()
VIDEO_KEY = uuid4()
CHAT_KEY = uuid4()
ACCOUNT_ID = uuid4()
PHOTO_POST = uuid4()
DELETED_POST = uuid4()
VIDEO_POST = uuid4()
SEED = f"""
INSERT INTO accounts (id, login, password_hash, role)
VALUES ('{ACCOUNT_ID}', 'backup-fixture', 'not-an-actual-password-hash', 'owner');
INSERT INTO posts (id, author_id, text, created_at)
VALUES ('{PHOTO_POST}', '{ACCOUNT_ID}', 'synthetic photo', now());
INSERT INTO post_photos (id, post_id, storage_key, position, content_type, size_bytes)
VALUES ('{uuid4()}', '{PHOTO_POST}', '{PHOTO_KEY}', 1, 'image/png', 5);
INSERT INTO posts (
    id, author_id, text, created_at, video_key,
    video_content_type, video_size_bytes, video_duration_ms
)
VALUES (
    '{VIDEO_POST}', '{ACCOUNT_ID}', 'synthetic video', now(), '{VIDEO_KEY}',
    'video/mp4', 5, 1000
);
INSERT INTO chat_messages (id, author_id, text, created_at)
VALUES ('{CHAT_KEY}', '{ACCOUNT_ID}', 'synthetic chat', now());
INSERT INTO chat_message_attachments (
    message_id, position, type, id, storage_key, content_type, size_bytes
)
VALUES ('{CHAT_KEY}', 1, 'photo', '{uuid4()}', '{CHAT_KEY}', 'image/png', 4);
"""
SEED_DELETED = f"""
INSERT INTO posts (id, author_id, text, created_at, deleted_at)
VALUES ('{DELETED_POST}', '{ACCOUNT_ID}', 'pending cleanup', now(), now());
INSERT INTO post_photos (id, post_id, storage_key, position, content_type, size_bytes)
VALUES ('{uuid4()}', '{DELETED_POST}', '{uuid4()}', 1, 'image/png', 5);
"""


def database_rows(db: str) -> str:
    return docker(
        "exec",
        db,
        "sh",
        "-ec",
        PG + PSQL + " -Atc 'SELECT text FROM posts UNION ALL "
        "SELECT text FROM chat_messages ORDER BY text'",
    )


def main() -> None:
    docker("image", "inspect", "family-ci-api:latest", "--format", "{{.Id}}")
    tag = uuid4().hex
    source = f"family-backup-ci-{tag}"
    target = f"family-restore-{tag}"
    assert source != target
    validate_local_engine()
    require_unused(source)
    require_unused(target)
    with TemporaryDirectory(prefix="family-backup-ci-") as directory:
        folder = Path(directory).resolve()
        env_file = folder / "fixture.env"
        env_file.write_text(SOURCE_ENV, encoding="utf-8")
        override = folder / "fixture.yaml"
        env_path = env_file.as_posix()
        override.write_text(
            "services:\n"
            "  api:\n"
            "    image: family-ci-api:latest\n"
            "    build: !reset null\n"
            "    volumes: !override\n"
            "      - type: bind\n"
            f'        source: "{env_path}"\n'
            "        target: /app/.env\n"
            "        read_only: true\n"
            "      - photos:/data\n",
            encoding="utf-8",
        )
        source_compose = (
            "compose",
            "-p",
            source,
            "--env-file",
            str(env_file),
            "-f",
            str(ROOT / "compose.yaml"),
            "-f",
            str(ROOT / "compose.private.yaml"),
            "-f",
            str(override),
        )
        try:
            docker(*source_compose, "up", "-d", "--wait", "--no-deps", "db")
            docker(*source_compose, "up", "-d", "--wait", "--no-deps", "api")
            db = find_container(source, "db")
            api = find_container(source, "api")
            docker("exec", db, "sh", "-ec", PG + PSQL + ' -c "$1"', "sh", SEED)
            docker(
                "exec",
                api,
                "sh",
                "-ec",
                f"printf photo > /data/photos/{PHOTO_KEY.hex}; "
                f"printf video > /data/photos/{VIDEO_KEY.hex}",
            )
            missing_copy = folder / "missing-chat-media"
            try:
                backup(source, missing_copy)
            except BackupError as error:
                assert "неполный оригинал" in str(error)
                assert not (missing_copy / "manifest.json").exists()
            else:
                raise AssertionError("Backup accepted a missing chat original")
            docker(*source_compose, "up", "-d", "--wait", "--no-deps", "api")
            docker(
                "exec", api, "sh", "-ec", f"printf chat > /data/photos/{CHAT_KEY.hex}"
            )
            backup(source, folder / "running-copy")
            assert inspect(api, "{{.State.Running}}") == "true"

            # Let the restarted process finish startup before sending SIGTERM again.
            docker(*source_compose, "up", "-d", "--wait", "--no-deps", "api")
            # A stopped API cannot purge this fixture before the backup.
            docker("stop", "--timeout", "60", api)
            docker("exec", db, "sh", "-ec", PG + PSQL + ' -c "$1"', "sh", SEED_DELETED)
            copy = folder / "copy"
            backup(source, copy)
            assert inspect(api, "{{.State.Running}}") == "false"

            restore(copy, env_file, target)
            restored_db = find_container(target, "db")
            assert restored_db != db
            assert (
                database_rows(restored_db)
                == database_rows(db)
                == "pending cleanup\nsynthetic chat\nsynthetic photo\nsynthetic video"
            )
            contents = docker(
                "run",
                "--rm",
                "--network",
                "none",
                "--mount",
                f"type=volume,source={target}_photos,target=/media,readonly",
                "postgres:17-alpine",
                "cat",
                f"/media/photos/{PHOTO_KEY.hex}",
                f"/media/photos/{VIDEO_KEY.hex}",
                f"/media/photos/{CHAT_KEY.hex}",
            )
            assert contents == "photovideochat"
            try:
                restore(copy, env_file, target)
            except BackupError:
                assert database_rows(restored_db) == database_rows(db)
            else:
                raise AssertionError(
                    "A second restore must not reuse an existing target"
                )
        finally:
            # Both exact names are disposable and generated only by this CI smoke test.
            try:
                docker(*compose_restore(target, env_file), "down", "-v")
            finally:
                docker(*source_compose, "down", "-v")
    print("Docker backup/restore PASS: database, photo and video, no overwrite")


if __name__ == "__main__":
    main()
