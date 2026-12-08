from __future__ import annotations

from pathlib import Path

from .config import connection_urls, load_dotenv
from .models import RunnerError
from .runner import export_source_schema, run_migration
from .schema import inspect_schema


def ask_schemas() -> list[str]:
    raw = input("Schema yang dipindahkan [public]: ").strip() or "public"
    return [item.strip() for item in raw.split(",") if item.strip()]


def print_json(value: dict) -> None:
    import json

    print()
    print(json.dumps(value, indent=2))
    print()


def run_tui() -> int:
    load_dotenv()

    try:
        source_url, target_url = connection_urls()
    except RunnerError as error:
        print(f"Galat: {error.message}")
        print("Salin .env.example menjadi .env, lalu isi dua connection string.")
        return 1

    print("KKN Migration Runner")
    print(f"Target database: {target_url.rsplit('/', 1)[-1].split('?', 1)[0]}")
    print()
    print("1. Ambil struktur Supabase")
    print("2. Rehearsal migration")
    print("3. Big-bang migration")
    print("q. Keluar")

    choice = input("\nPilih tindakan: ").strip().lower()
    schemas = ask_schemas()
    artifacts = Path("artifacts")

    try:
        if choice == "1":
            export_source_schema(source_url, schemas, artifacts / "source-schema.sql")
            inventory = inspect_schema(source_url, schemas)
            (artifacts / "source-inventory.json").parent.mkdir(parents=True, exist_ok=True)
            import json

            (artifacts / "source-inventory.json").write_text(
                json.dumps(inventory, indent=2) + "\n",
                encoding="utf-8",
            )
            print("Struktur tersimpan di artifacts/source-schema.sql")
            print("Inventaris tersimpan di artifacts/source-inventory.json")
            return 0

        if choice == "2":
            result = run_migration(
                mode="rehearse",
                source_url=source_url,
                target_url=target_url,
                schemas=schemas,
                archive_dir=artifacts,
            )
            print_json(result)
            return 0 if result["status"] == "passed" else 1

        if choice == "3":
            confirmation = input(
                "Ketik BIG-BANG jika semua write Supabase sudah dihentikan: "
            ).strip()
            if confirmation != "BIG-BANG":
                print("Big-bang dibatalkan.")
                return 1

            result = run_migration(
                mode="big-bang",
                source_url=source_url,
                target_url=target_url,
                schemas=schemas,
                archive_dir=artifacts,
            )
            print_json(result)
            return 0 if result["status"] == "passed" else 1

        if choice == "q":
            return 0

        print("Pilihan tidak dikenal.")
        return 1

    except RunnerError as error:
        print_json(
            {
                "status": "failed",
                "failed_at": error.stage,
                "reason": error.message,
                "ready_for_switch": False,
            }
        )
        return 1

