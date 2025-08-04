#!/usr/bin/env python3
"""Automatically add common type hints to Python files."""

import ast
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple


def add_common_type_hints(file_path: Path) -> bool:
    """Add common type hints to a file."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        original_content = content

        # Add return type None to __init__ methods
        content = re.sub(r"(def __init__\(self[^)]*\))(\s*:)", r"\1 -> None\2", content)

        # Add return type None to functions that don't return anything
        # This is more complex and requires AST analysis

        # Add common parameter type hints for FastAPI routes
        if "routers" in str(file_path):
            # Add Session type hint for db parameters
            if "from sqlalchemy.orm import Session" not in content:
                if "get_db" in content:
                    content = add_import_after_existing(
                        content, "from sqlalchemy.orm import Session"
                    )
            content = re.sub(
                r"(\bdb)(\s*=\s*Depends\(get_db\))", r"\1: Session\2", content
            )

            # Add User type hint for current_user parameters
            if "from api.entities.core.user import User" not in content:
                if "get_current_user" in content:
                    content = add_import_after_existing(
                        content, "from api.entities.core.user import User"
                    )
            content = re.sub(
                r"(\bcurrent_user)(\s*=\s*Depends\(get_current_user\))",
                r"\1: User\2",
                content,
            )

        # Add common parameter type hints for services
        if "services" in str(file_path):
            # Add Session type hint for db/db_session parameters in __init__
            if "Session" not in content and "def __init__" in content:
                content = add_import_after_existing(
                    content, "from sqlalchemy.orm import Session"
                )
            content = re.sub(
                r"def __init__\(self,\s*(\bdb(?:_session)?)\)",
                r"def __init__(self, \1: Session)",
                content,
            )

        # Add return type Dict[str, Any] for methods that likely return dictionaries
        if "Dict" not in content and "return {" in content:
            content = add_import_after_existing(content, "from typing import Dict, Any")

        # Add UUID imports where needed
        if "UUID" in content and "from uuid import UUID" not in content:
            content = add_import_after_existing(content, "from uuid import UUID")

        # Add datetime imports where needed
        if "datetime" in content and "from datetime import datetime" not in content:
            content = add_import_after_existing(
                content, "from datetime import datetime"
            )

        # Write back if changed
        if content != original_content:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            return True

        return False

    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return False


def add_import_after_existing(content: str, new_import: str) -> str:
    """Add an import statement after existing imports."""
    lines = content.split("\n")

    # Find the last import statement
    last_import_idx = -1
    for i, line in enumerate(lines):
        if line.startswith(("import ", "from ")) and not line.startswith("from ."):
            last_import_idx = i

    if last_import_idx >= 0:
        # Check if this import already exists
        if new_import not in content:
            lines.insert(last_import_idx + 1, new_import)
    else:
        # No imports found, add after module docstring
        docstring_end = -1
        in_docstring = False
        for i, line in enumerate(lines):
            if line.strip().startswith('"""'):
                if not in_docstring:
                    in_docstring = True
                else:
                    docstring_end = i
                    break

        if docstring_end >= 0:
            lines.insert(docstring_end + 1, "")
            lines.insert(docstring_end + 2, new_import)
        else:
            lines.insert(0, new_import)

    return "\n".join(lines)


def process_high_priority_files() -> None:
    """Process files that would benefit most from type hints."""
    priority_files = [
        # Services
        "api/services/core/auth_service.py",
        "api/services/core/user_service.py",
        "api/services/core/account_service.py",
        "api/services/core/organization_service.py",
        "api/services/domains/capex/capex_service.py",
        "api/services/integrations/assistant_service.py",
        "api/services/integrations/file_upload_service.py",
        # Routers
        "api/routers/core/auth.py",
        "api/routers/core/accounts.py",
        "api/routers/core/health.py",
        "api/routers/agents/agent_router.py",
        "api/routers/assistants/assistant_router.py",
        # Key classes
        "api/framework/middleware/auth.py",
        "api/dependencies.py",
    ]

    print("🔧 Adding type hints to high-priority files...\n")

    modified_count = 0
    for file_path_str in priority_files:
        file_path = Path(file_path_str)
        if file_path.exists():
            if add_common_type_hints(file_path):
                print(f"✅ Modified: {file_path}")
                modified_count += 1
            else:
                print(f"⏭️  Skipped: {file_path} (no changes needed)")
        else:
            print(f"❌ Not found: {file_path}")

    print(f"\n✨ Modified {modified_count} files with type hints")


def main():
    """Main function."""
    process_high_priority_files()

    print("\n💡 Next steps:")
    print("1. Review the changes with 'git diff'")
    print("2. Run 'mypy' to check type correctness")
    print("3. Add more specific type hints manually where needed")
    print("4. Consider using 'MonkeyType' to generate type hints from runtime data")


if __name__ == "__main__":
    main()
