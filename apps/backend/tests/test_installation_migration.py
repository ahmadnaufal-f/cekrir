import importlib.util
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError


def test_installation_migration_enforces_order_constraints(test_database_url):
    path = (
        Path(__file__).resolve().parents[1]
        / "migrations/versions/20261203_0015_installation_foundation.py"
    )
    spec = importlib.util.spec_from_file_location("installation_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine(test_database_url.replace("postgresql://", "postgresql+psycopg://", 1))
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            schema = "installation_test_" + uuid4().hex
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            connection.execute(text(f'SET LOCAL search_path TO "{schema}"'))
            connection.execute(text("CREATE TABLE locations (id uuid PRIMARY KEY)"))
            connection.execute(text("CREATE TABLE cekrir_user (id uuid PRIMARY KEY)"))
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                admin, location, other_location = uuid4(), uuid4(), uuid4()
                connection.execute(text("INSERT INTO cekrir_user VALUES (:id)"), {"id": admin})
                connection.execute(
                    text("INSERT INTO locations VALUES (:a), (:b)"),
                    {"a": location, "b": other_location},
                )
                quotes = [uuid4() for _ in range(3)]
                for quote in quotes:
                    connection.execute(
                        text("""INSERT INTO installation_quotes
                        (id, location_id, admin_user_id, address_ciphertext, address_key_id,
                         product_code, pricing_version, amount, expires_at)
                        VALUES (:id, :location, :admin, :cipher,
                                'key', 'install', 'v1', 1, now())"""),
                        {"id": quote, "location": location, "admin": admin, "cipher": b"test"},
                    )
                insert = text("""INSERT INTO installation_orders
                    (quote_id, location_id, admin_user_id, idempotency_key)
                    VALUES (:quote, :location, :admin, :key)""")

                def add(quote, location_id, key):
                    connection.execute(
                        insert,
                        {"quote": quote, "location": location_id, "admin": admin, "key": key},
                    )

                add(quotes[0], location, "first")
                with pytest.raises(IntegrityError), connection.begin_nested():
                    add(quotes[1], location, "second")
                with pytest.raises(IntegrityError), connection.begin_nested():
                    add(quotes[1], other_location, "third")
                with pytest.raises(IntegrityError), connection.begin_nested():
                    connection.execute(
                        text("UPDATE installation_orders SET fulfillment_status = 'completed'")
                    )
                connection.execute(
                    text(
                        "UPDATE installation_orders SET status = 'paid', "
                        "fulfillment_status = 'completed'"
                    )
                )
                with pytest.raises(IntegrityError), connection.begin_nested():
                    add(quotes[1], location, "first")
                add(quotes[1], location, "second")
                migration.downgrade()
        finally:
            transaction.rollback()
            engine.dispose()
