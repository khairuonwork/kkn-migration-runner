from __future__ import annotations

from datetime import UTC, datetime

import psycopg
from psycopg.rows import dict_row


def inspect_schema(source_url: str, schemas: list[str]) -> dict:
    tables: list[dict] = []

    table_query = """
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_type = 'BASE TABLE'
          AND table_schema = ANY(%s)
        ORDER BY table_schema, table_name
    """

    column_query = """
        SELECT
            column_name,
            data_type,
            udt_name,
            is_nullable,
            column_default,
            is_identity
        FROM information_schema.columns
        WHERE table_schema = %s
          AND table_name = %s
        ORDER BY ordinal_position
    """

    primary_key_query = """
        SELECT attribute.attname
        FROM pg_constraint constraint
        JOIN pg_class relation ON relation.oid = constraint.conrelid
        JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
        JOIN unnest(constraint.conkey) WITH ORDINALITY AS key(attnum, ordinality)
          ON TRUE
        JOIN pg_attribute attribute
          ON attribute.attrelid = relation.oid
         AND attribute.attnum = key.attnum
        WHERE constraint.contype = 'p'
          AND namespace.nspname = %s
          AND relation.relname = %s
        ORDER BY key.ordinality
    """

    trigger_query = """
        SELECT trigger.tgname
        FROM pg_trigger trigger
        JOIN pg_class relation ON relation.oid = trigger.tgrelid
        JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
        WHERE NOT trigger.tgisinternal
          AND namespace.nspname = %s
          AND relation.relname = %s
        ORDER BY trigger.tgname
    """

    sequence_query = """
        SELECT
            column_name,
            pg_get_serial_sequence(
                format('%I.%I', %s, %s),
                column_name
            ) AS sequence_name
        FROM information_schema.columns
        WHERE table_schema = %s
          AND table_name = %s
          AND (
              is_identity = 'YES'
              OR column_default LIKE 'nextval%%'
          )
        ORDER BY ordinal_position
    """

    constraint_query = """
        SELECT
            constraint.conname,
            constraint.contype,
            pg_get_constraintdef(constraint.oid) AS definition
        FROM pg_constraint constraint
        JOIN pg_class relation ON relation.oid = constraint.conrelid
        JOIN pg_namespace namespace ON namespace.oid = relation.relnamespace
        WHERE namespace.nspname = %s
          AND relation.relname = %s
        ORDER BY constraint.contype, constraint.conname
    """

    index_query = """
        SELECT indexname, indexdef
        FROM pg_indexes
        WHERE schemaname = %s
          AND tablename = %s
        ORDER BY indexname
    """

    extension_query = """
        SELECT extension.extname, extension.extversion
        FROM pg_extension extension
        ORDER BY extension.extname
    """

    with psycopg.connect(
        source_url, row_factory=dict_row
    ) as connection, connection.cursor() as cursor:
        cursor.execute("SHOW server_version")
        database_version = cursor.fetchone()["server_version"]

        cursor.execute(extension_query)
        extensions = list(cursor.fetchall())

        cursor.execute(table_query, (schemas,))
        raw_tables = cursor.fetchall()

        for raw_table in raw_tables:
            schema = raw_table["table_schema"]
            name = raw_table["table_name"]

            cursor.execute(column_query, (schema, name))
            columns = list(cursor.fetchall())

            cursor.execute(primary_key_query, (schema, name))
            primary_key = [row["attname"] for row in cursor.fetchall()]

            cursor.execute(trigger_query, (schema, name))
            triggers = [row["tgname"] for row in cursor.fetchall()]

            cursor.execute(sequence_query, (schema, name, schema, name))
            sequences = list(cursor.fetchall())

            cursor.execute(constraint_query, (schema, name))
            constraints = list(cursor.fetchall())

            cursor.execute(index_query, (schema, name))
            indexes = list(cursor.fetchall())

            tables.append(
                {
                    "schema": schema,
                    "name": name,
                    "columns": columns,
                    "primary_key": primary_key,
                    "triggers": triggers,
                    "sequences": sequences,
                    "constraints": constraints,
                    "indexes": indexes,
                }
            )

    return {
        "inspected_at": datetime.now(UTC).isoformat(),
        "source": {
            "postgresql_version": database_version,
            "schemas": schemas,
        },
        "extensions": extensions,
        "tables": tables,
    }

