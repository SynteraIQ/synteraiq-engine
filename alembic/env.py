# alembic/env.py
from __future__ import annotations
import os
import sys
from pathlib import Path
from typing import Sequence, Union

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import Connection
from sqlalchemy import text

# -----------------------------------------------------------------------------
# Ensure project root on sys.path
# -----------------------------------------------------------------------------
THIS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = THIS_DIR.parent  # adjust if your structure differs
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# -----------------------------------------------------------------------------
# Import your Base metadata
# -----------------------------------------------------------------------------
# Base is defined in your core base module as `Base = declarative_base()`
try:
    from core_platform.entities.base import Base  # <-- your declarative base
except Exception as exc:
    raise RuntimeError("Failed to import Base from core_platform.entities.base") from exc

target_metadata = Base.metadata

# -----------------------------------------------------------------------------
# Best-effort model imports (safe if modules don't exist yet)
# You can grow this list as you add modules. Missing imports are ignored.
# -----------------------------------------------------------------------------
AUTO_IMPORT_MODULES = [
    # knowledge graph (kb_graph_entities / kb_graph_relations)
    "core_platform.entities.knowledge.kb_graph",
    # identity / core
    "core_platform.entities.account",
    "core_platform.entities.workspace",
    "core_platform.entities.user",
    "core_platform.entities.role",
    # rbac
    "core_platform.entities.permission",
    "core_platform.entities.role_permission",
    "core_platform.entities.account_membership",
    "core_platform.entities.workspace_membership",
    # # domain
    # "core_platform.entities.department",
    # "core_platform.entities.aop_project",
    # "core_platform.entities.dop_rule",
    # "core_platform.entities.proposal",
    # "core_platform.entities.proposal_attachment",
    # "core_platform.entities.approvals",
    # "core_platform.entities.reallocation",
    # "core_platform.entities.iowbs",
    # "core_platform.entities.notifications",
]

ENV_EXTRA_IMPORTS = os.getenv("ALEMBIC_AUTO_IMPORTS")
if ENV_EXTRA_IMPORTS:
    AUTO_IMPORT_MODULES.extend([m.strip() for m in ENV_EXTRA_IMPORTS.split(",") if m.strip()])

def _import_models():
    for mod in AUTO_IMPORT_MODULES:
        try:
            __import__(mod)
        except Exception:
            # It's OK if some modules don't exist yet while you iterate entity-by-entity
            pass

_import_models()

# -----------------------------------------------------------------------------
# Alembic Config
# -----------------------------------------------------------------------------
config = context.config

# If DATABASE_URL is present, override the ini value
db_url = os.getenv("DATABASE_URL")
if db_url:
    config.set_main_option("sqlalchemy.url", db_url)

# -----------------------------------------------------------------------------
# Helpers: skip empty autogenerates, and (optionally) filter objects
# -----------------------------------------------------------------------------
def process_revision_directives(context, revision, directives):
    """Drop empty autogenerate revisions."""
    if getattr(context.config.cmd_opts, "autogenerate", False):
        script = directives[0]
        if script.upgrade_ops.is_empty():
            directives[:] = []

def include_object(object, name, type_, reflected, compare_to):
    # Example: skip Alembic's version table if you keep it custom; otherwise just return True
    return True

# -----------------------------------------------------------------------------
# Offline & Online migration runners
# -----------------------------------------------------------------------------
def run_migrations_offline() -> None:
    """Run migrations without a DB connection (emit SQL)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        process_revision_directives=process_revision_directives,
        include_object=include_object,
        render_as_batch=False,  # set True only if you need SQLite batch mode
    )

    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online() -> None:
    """Run migrations with a live DB connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section) or {},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
    )

    with connectable.connect() as connection:
        # Ensure the target schema is available if you use custom schemas; for public schema it's fine.
        # connection.execute(text("SET search_path TO public"))

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            process_revision_directives=process_revision_directives,
            include_object=include_object,
            render_as_batch=False,
        )

        with context.begin_transaction():
            context.run_migrations()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
