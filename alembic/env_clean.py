# env.py (production-grade for Postgres)
import os
import sys
import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text
from sqlalchemy.engine import Connection

# -------------------------------------------------------------------
# Make project imports resolve when Alembic runs from /alembic
# -------------------------------------------------------------------
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

# -------------------------------------------------------------------
# Import Base + register all models so autogenerate sees them
# (Keep these imports lightweight; avoid importing app services here)
# -------------------------------------------------------------------
from core_platform.entities.core.base import Base
from core_platform.entities.core import (
    account, user, workspace, role, permission, user_role
)
from core_platform.entities.core.workflow import (
    workflow_definition, workflow_run, workflow_template
)
from core_platform.entities.finance.capex import (
    capex_proposal, aop_project, approval_threshold
)

# -------------------------------------------------------------------
# Alembic config & logging
# -------------------------------------------------------------------
config = context.config

# Prefer env var over alembic.ini if not set
if not config.get_main_option("sqlalchemy.url"):
    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/synteraiq_engine",
    )
    config.set_main_option("sqlalchemy.url", database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

logger = logging.getLogger("alembic.env")

# -------------------------------------------------------------------
# Metadata for autogenerate
# -------------------------------------------------------------------
target_metadata = Base.metadata  # should include a naming_convention on Base.metadata

# -------------------------------------------------------------------
# Schema / behavior knobs via env
# -------------------------------------------------------------------
DB_SCHEMAS = [
    s.strip() for s in os.environ.get("DB_SCHEMAS", "public").split(",") if s.strip()
]
VERSION_TABLE_SCHEMA = os.environ.get("DB_SCHEMA", DB_SCHEMAS[0])

RENDER_AS_BATCH = os.environ.get("ALEMBIC_RENDER_AS_BATCH", "false").lower() == "true"
TX_PER_MIGRATION = os.environ.get("ALEMBIC_TX_PER_MIGRATION", "true").lower() == "true"

# Timeouts (ms); use Postgres SET LOCAL so they apply during migrations only
LOCK_TIMEOUT_MS = int(os.environ.get("ALEMBIC_LOCK_TIMEOUT_MS", "5000"))
STMT_TIMEOUT_MS = int(os.environ.get("ALEMBIC_STATEMENT_TIMEOUT_MS", "600000"))  # 10m

SET_SESSION_TIMEZONE = os.environ.get("ALEMBIC_TIMEZONE", "UTC")

# -------------------------------------------------------------------
# Object filters to keep diffs clean
# -------------------------------------------------------------------
SKIP_TABLES = {
    "alembic_version",   # Alembic's own table
    # Add ephemeral/memoization tables here if you create them later:
    # "grant_cache",
}
SKIP_TYPES = {"view", "materialized_view"}

def include_object(object_, name, type_, reflected, compare_to):
    """Return False for objects Alembic shouldn't manage."""
    if type_ == "table" and name in SKIP_TABLES:
        return False
    if type_ in SKIP_TYPES:
        return False
    # Avoid noise from indexes auto-created by extensions
    if type_ == "index" and name.startswith("pg_"):
        return False
    return True

def process_revision_directives(context_, revision, directives):
    """Drop empty autogenerate revisions to keep history clean."""
    if getattr(config.cmd_opts, "autogenerate", False):
        script = directives[0]
        if script.upgrade_ops.is_empty():
            directives[:] = []
            logger.info("No schema changes detected; skipping empty migration.")

def _configure_common_kwargs():
    """
    Common options for both offline and online mode to ensure stable diffs
    and safe execution semantics.
    """
    return dict(
        target_metadata=target_metadata,
        include_schemas=False,                 # set True only if you manage multiple named schemas explicitly
        version_table_schema=VERSION_TABLE_SCHEMA,
        include_object=include_object,
        process_revision_directives=process_revision_directives,
        compare_type=True,                     # catch enum/length/nullable changes
        compare_server_default=True,           # keep defaults in sync
        render_as_batch=RENDER_AS_BATCH,       # SQLite dev mode only
        transaction_per_migration=TX_PER_MIGRATION,
    )

# -------------------------------------------------------------------
# Offline mode: emits SQL
# -------------------------------------------------------------------
def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    # In offline mode, schema selection is left to DBA or preamble in the script
    context.configure(
        url=url,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **_configure_common_kwargs(),
    )
    with context.begin_transaction():
        context.run_migrations()

# -------------------------------------------------------------------
# Online mode: runs against a live DB
# -------------------------------------------------------------------
def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy_",
        poolclass=pool.NullPool,
        future=True,
    )

    with connectable.connect() as connection:  # type: Connection
        # Session hygiene for deterministic behavior in CI/CD
        try:
            connection.execute(text(f"SET TIME ZONE '{SET_SESSION_TIMEZONE}'"))
            connection.execute(text(f"SET lock_timeout = '{LOCK_TIMEOUT_MS}ms'"))
            connection.execute(text(f"SET statement_timeout = '{STMT_TIMEOUT_MS}ms'"))
            # Optional: if you manage multiple schemas, set search_path here
            if DB_SCHEMAS:
                sp = ", ".join(DB_SCHEMAS)
                connection.execute(text(f"SET search_path TO {sp}"))
        except Exception as exc:  # pragma: no cover
            logger.warning("Could not set session params (%s)", exc)

        context.configure(
            connection=connection,
            **_configure_common_kwargs(),
        )

        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
