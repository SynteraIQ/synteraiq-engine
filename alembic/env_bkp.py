import os
import sys
import logging
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# --- Python path so imports resolve when Alembic runs from /alembic ---
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

# --- Import your Base + register all models for autogenerate ---
from core_platform.entities.core.base import Base

# Import all entity classes so they register with SQLAlchemy metadata
from core_platform.entities.core import (
    Account, User, Workspace, Department, Role, Permission, UserRole,
    WorkflowDefinition, WorkflowRun, StepRun
)
from core_platform.entities.finance.capex import (
    CapExProposal, AOPProject, AOPProjectYear, ApprovalThreshold
)

# --- Alembic config object & logging ---
config = context.config
if not config.get_main_option("sqlalchemy.url"):
    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/synteraiq_engine",
    )
    config.set_main_option("sqlalchemy.url", database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

logger = logging.getLogger("alembic.env")

# --- Metadata for autogenerate ---
target_metadata = Base.metadata

# --- Schema settings (override via env if needed) ---
DB_SCHEMA = os.environ.get("DB_SCHEMA", "public")

def include_object(object, name, type_, reflected, compare_to):
    """Skip objects Alembic shouldn't manage."""
    # don't try to diff Alembic's own version table
    if type_ == "table" and name == "alembic_version":
        return False
    return True

def process_revision_directives(context_, revision, directives):
    """Drop empty autogenerate revisions to keep history clean."""
    if getattr(config.cmd_opts, "autogenerate", False):
        script = directives[0]
        if script.upgrade_ops.is_empty():
            directives[:] = []
            logger.info("No changes in schema detected; skipping empty migration.")

def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL to script)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        include_schemas=False,               # using search_path; set True if you manage multiple schemas explicitly
        version_table_schema=DB_SCHEMA,
        include_object=include_object,
        process_revision_directives=process_revision_directives,
    )

    with context.begin_transaction():
        # In offline mode we usually don't SET search_path; the DBA can set it when running the script.
        context.run_migrations()

def run_migrations_online() -> None:
    """Run migrations in 'online' mode (apply to a live DB)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
    )

    with connectable.connect() as connection:
        # Note: public schema is default, no need to set search_path
        
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,                 # detect ENUM/length/nullable changes, etc.
            compare_server_default=True,       # detect default changes
            include_schemas=False,             # True if you want to autogen across schemas
            version_table_schema=DB_SCHEMA,
            render_as_batch=False,             # set True only for SQLite
            include_object=include_object,
            process_revision_directives=process_revision_directives,
        )

        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
