from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

import psycopg

from .models import RunnerError


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as archive:
        for chunk in iter(lambda: archive.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_command(command: list[str], env: dict[str, str], stage: str) -> None:
    result = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RunnerError(stage, f"{stage} gagal.")


def database_label(database_url: str) -> str:
    parsed = urlparse(database_url)
    return parsed.path.strip("/") or "target"


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


@contextmanager
def postgres_service_env(database_url: str, service_name: str):
    parsed = urlparse(database_url)

    if parsed.scheme not in {"postgres", "postgresql"}:
        raise RunnerError("validate_config", "connection string PostgreSQL tidak valid")
    if not parsed.hostname or not parsed.username or not parsed.path.strip("/"):
        raise RunnerError("validate_config", "connection string PostgreSQL tidak lengkap")
    if parsed.password is None:
        raise RunnerError("validate_config", "password PostgreSQL tidak ditemukan")

    host = parsed.hostname
    port = str(parsed.port or 5432)
    database = parsed.path.strip("/")
    username = unquote(parsed.username)
    password = unquote(parsed.password)

    with tempfile.TemporaryDirectory(prefix="kkn-migration-") as temp_dir:
        directory = Path(temp_dir)
        directory.chmod(0o700)
        service_file = directory / "pg_service.conf"
        pass_file = directory / ".pgpass"

        lines = [
            f"[{service_name}]",
            f"host={host}",
            f"port={port}",
            f"dbname={database}",
            f"user={username}",
        ]
        lines.extend(f"{key}={value}" for key, value in parse_qsl(parsed.query))

        service_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        service_file.chmod(0o600)
        pass_file.write_text(
            ":".join(
                map(pgpass_escape, [host, port, database, username, password])
            )
            + "\n",
            encoding="utf-8",
        )
        pass_file.chmod(0o600)

        environment = os.environ.copy()
        environment.update(
            {
                "PGSERVICE": service_name,
                "PGSERVICEFILE": str(service_file),
                "PGPASSFILE": str(pass_file),
            }
        )
        yield environment


def ensure_target_is_empty(target_url: str) -> None:
    query = """
        SELECT namespace.nspname, relation.relname
        FROM pg_class relation
        JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
        WHERE relation.relkind IN ('r', 'p')
          AND namespace.nspname NOT IN ('pg_catalog', 'information_schema')
          AND namespace.nspname NOT LIKE 'pg_toast%'
        ORDER BY namespace.nspname, relation.relname
    """
    with psycopg.connect(target_url) as connection, connection.cursor() as cursor:
        cursor.execute(query)
        rows = cursor.fetchall()

    if rows:
        examples = ", ".join(f"{schema}.{table}" for schema, table in rows[:5])
        raise RunnerError("prepare_target", f"database target tidak kosong: {examples}")


def table_counts(database_url: str, schemas: list[str]) -> dict[str, int]:
    table_query = """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_type = 'BASE TABLE'
          AND table_schema = ANY(%s)
        ORDER BY table_schema, table_name
    """
    counts: dict[str, int] = {}

    with psycopg.connect(database_url) as connection, connection.cursor() as cursor:
        cursor.execute(table_query, (schemas,))
        tables = cursor.fetchall()

        for schema, table in tables:
            quoted = f"{quote_identifier(schema)}.{quote_identifier(table)}"
            cursor.execute(f"SELECT count(*) FROM {quoted}")
            counts[f"{schema}.{table}"] = cursor.fetchone()[0]

    return counts


def export_source_schema(source_url: str, schemas: list[str], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "pg_dump",
        "--schema-only",
        "--no-owner",
        "--no-privileges",
        "--dbname",
        "service=source",
        "--file",
        str(output_path),
    ]
    command.extend(f"--schema={schema}" for schema in schemas)

    with postgres_service_env(source_url, "source") as environment:
        run_command(command, environment, "export_schema")


def dump_source(source_url: str, schemas: list[str], archive_path: Path) -> None:
    command = [
        "pg_dump",
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        "--dbname",
        "service=source",
        "--file",
        str(archive_path),
    ]
    command.extend(f"--schema={schema}" for schema in schemas)

    with postgres_service_env(source_url, "source") as environment:
        run_command(command, environment, "dump_source")


def restore_target(target_url: str, archive_path: Path) -> None:
    command = [
        "pg_restore",
        "--no-owner",
        "--no-privileges",
        "--exit-on-error",
        "--dbname",
        "service=target",
        str(archive_path),
    ]
    with postgres_service_env(target_url, "target") as environment:
        run_command(command, environment, "restore_target")


def run_migration(
    *,
    mode: str,
    source_url: str,
    target_url: str,
    schemas: list[str],
    archive_dir: Path,
) -> dict:
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.chmod(0o700)
    archive_path = archive_dir / f"{run_id}-{mode}.dump"

    ensure_target_is_empty(target_url)
    source_counts = table_counts(source_url, schemas)
    dump_source(source_url, schemas, archive_path)
    archive_sha256 = sha256_file(archive_path)
    restore_target(target_url, archive_path)
    target_counts = table_counts(target_url, schemas)
    row_counts_match = source_counts == target_counts

    return {
        "run_id": run_id,
        "mode": mode,
        "status": "passed" if row_counts_match else "failed",
        "source": {"schemas": schemas},
        "target": {"database": database_label(target_url)},
        "archive": {
            "path": str(archive_path),
            "sha256": archive_sha256,
            "bytes": archive_path.stat().st_size,
        },
        "checks": {"row_counts_match": row_counts_match},
        "ready_for_switch": row_counts_match,
    }

