import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from brewing_api.platform.database import engine

pytestmark = pytest.mark.integration


def _migration_head() -> str:
    """Current Alembic head, so adding a migration needs no test edits."""
    from alembic.config import Config as _Config
    from alembic.script import ScriptDirectory

    ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    return ScriptDirectory.from_config(_Config(str(ini))).get_current_head()


def test_postgres_immutability_triggers_are_installed():
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL integration database is not configured")
    with engine.connect() as connection:
        trigger_names = set(
            connection.execute(
                text(
                    "SELECT tgname FROM pg_trigger "
                    "WHERE NOT tgisinternal AND tgname IN "
                    "('recipe_version_immutable', 'measurement_completed_immutable', "
                    "'inventory_ledger_immutable')"
                )
            ).scalars()
        )
    assert trigger_names == {
        "recipe_version_immutable",
        "measurement_completed_immutable",
        "inventory_ledger_immutable",
    }


def test_migration_head_and_immutability_are_enforced_by_postgres():
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL integration database is not configured")
    now = datetime.now(UTC)
    recipe_id = uuid.uuid4()
    version_id = uuid.uuid4()
    session_id = uuid.uuid4()
    stage_id = uuid.uuid4()
    measurement_id = uuid.uuid4()
    user_id = uuid.uuid4()
    with engine.connect() as connection, connection.begin():
        # Database is at the current Alembic head after `alembic upgrade head`.
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
            _migration_head()
        )
        connection.execute(
            text(
                "INSERT INTO users (id, created_at, username, password_hash, is_active) "
                "VALUES (:id, :now, :username, 'integration-test-hash', true)"
            ),
            {"id": user_id, "now": now, "username": f"integration-{user_id}"},
        )
        connection.execute(
            text(
                "INSERT INTO recipes (id, created_at, owner_id, name) "
                "VALUES (:id, :now, :owner, 'Trigger Test')"
            ),
            {"id": recipe_id, "now": now, "owner": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO recipe_versions "
                "(id, created_at, recipe_id, version_number, target_mash_temperature, "
                "mash_temperature_unit, target_mash_ph, mash_ph_tolerance, "
                "target_mash_gravity, mash_gravity_tolerance, planned_mash_duration_minutes) "
                "VALUES (:id, :now, :recipe, 1, 152, 'degF', 5.3, .05, 1.05, .003, 60)"
            ),
            {"id": version_id, "now": now, "recipe": recipe_id},
        )
        connection.execute(
            text(
                "INSERT INTO brew_sessions "
                "(id, created_at, user_id, recipe_version_id, status, "
                "target_mash_temperature, mash_temperature_unit, target_mash_ph, "
                "mash_ph_tolerance, target_mash_gravity, mash_gravity_tolerance, "
                "planned_mash_duration_minutes) VALUES "
                "(:id, :now, :user, :version, 'ACTIVE', 152, 'degF', 5.3, .05, 1.05, .003, 60)"
            ),
            {"id": session_id, "now": now, "user": user_id, "version": version_id},
        )
        savepoint = connection.begin_nested()
        with pytest.raises(DBAPIError, match="immutable"):
            connection.execute(
                text("UPDATE recipe_versions SET target_mash_ph = 5.4 WHERE id = :id"),
                {"id": version_id},
            )
        savepoint.rollback()

        connection.execute(
            text(
                "INSERT INTO brew_stages "
                "(id, created_at, brew_session_id, name, status, started_at, completed_at, "
                "target_duration_seconds, target_temperature, temperature_unit, target_ph, "
                "ph_tolerance, target_gravity, gravity_tolerance) VALUES "
                "(:id, :now, :session, 'MASH', 'COMPLETED', :now, :now, 3600, 152, "
                "'degF', 5.3, .05, 1.05, .003)"
            ),
            {"id": stage_id, "now": now, "session": session_id},
        )
        connection.execute(
            text(
                "INSERT INTO measurements "
                "(id, created_at, brew_stage_id, brew_session_id, measurement_type, value, unit, "
                "measured_at, provenance) "
                "VALUES (:id, :now, :stage, :session, 'MASH_PH', 5.3, 'pH', :now, 'BREWER')"
            ),
            {"id": measurement_id, "now": now, "stage": stage_id, "session": session_id},
        )
        savepoint = connection.begin_nested()
        with pytest.raises(DBAPIError, match="immutable"):
            connection.execute(
                text("UPDATE measurements SET value = 5.4 WHERE id = :id"),
                {"id": measurement_id},
            )
        savepoint.rollback()
        connection.rollback()


def test_accounts_migration_keeps_the_brewery_its_data_and_its_sessions():
    if engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL integration database is not configured")
    from sqlalchemy import create_engine

    from tests.test_phase3_migration import (
        _autocommit_engine,
        _render,
        _run_alembic,
        _terminate_and_drop,
        _url_for,
    )

    database = "accounts_mig_validation"
    target = _render(_url_for(database))
    admin = _autocommit_engine()
    try:
        _terminate_and_drop(admin, database)
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{database}"'))
        _run_alembic(target, "upgrade", "0029_brewery_name_logo")
        disposable = create_engine(target)
        ids = {"user": uuid.uuid4(), "row": uuid.uuid4(), "now": datetime.now(UTC)}
        with disposable.begin() as connection:
            for statement in (
                "INSERT INTO users (id, created_at, username, password_hash, is_active, "
                "brewery_name) VALUES (:user, :now, 'brewer', 'old-hash', true, 'Home')",
                "INSERT INTO recipes (id, created_at, owner_id, name) "
                "VALUES (:row, :now, :user, 'House Pale')",
                "INSERT INTO auth_sessions (id, created_at, user_id, token_hash, expires_at) "
                "VALUES (:row, :now, :user, 'token', :now)",
            ):
                connection.execute(text(statement), ids)
        _run_alembic(target, "upgrade", "0030_accounts")
        with disposable.begin() as connection:
            row = connection.execute(
                text(
                    "SELECT a.username, a.password_hash, a.is_admin, u.brewery_name, r.name "
                    "FROM auth_sessions s JOIN accounts a ON a.id = s.account_id "
                    "JOIN brewery_members m ON m.account_id = a.id AND m.brewery_id = s.user_id "
                    "JOIN users u ON u.id = m.brewery_id JOIN recipes r ON r.owner_id = u.id"
                )
            ).one()
            assert tuple(row) == ("brewer", "old-hash", True, "Home", "House Pale")
            connection.execute(text("UPDATE accounts SET password_hash = 'new-hash'"))
        _run_alembic(target, "downgrade", "0029_brewery_name_logo")
        with disposable.connect() as connection:
            assert connection.scalar(text("SELECT password_hash FROM users")) == "new-hash"
            assert connection.scalar(text("SELECT count(*) FROM recipes")) == 1
            assert connection.scalar(text("SELECT count(*) FROM auth_sessions")) == 1
        disposable.dispose()
    finally:
        _terminate_and_drop(admin, database)
        admin.dispose()
