from kkn_migration_runner.config import load_dotenv


def test_load_dotenv_reads_only_expected_connection_strings(tmp_path, monkeypatch):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "SOURCE_DATABASE_URL=postgresql://source\n"
        "TARGET_DATABASE_URL=postgresql://target\n"
        "OTHER_VALUE=ignored\n"
    )

    monkeypatch.delenv("SOURCE_DATABASE_URL", raising=False)
    monkeypatch.delenv("TARGET_DATABASE_URL", raising=False)

    load_dotenv(dotenv)

    assert __import__("os").environ["SOURCE_DATABASE_URL"] == "postgresql://source"
    assert __import__("os").environ["TARGET_DATABASE_URL"] == "postgresql://target"

