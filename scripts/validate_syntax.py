#!/usr/bin/env python3
"""Validate Python syntax in all project files."""

import ast
import sys
from pathlib import Path
from typing import List, Tuple


def check_syntax(file_path: Path) -> Tuple[bool, str]:
    """Check if a Python file has valid syntax."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            ast.parse(content)
        return True, ""
    except SyntaxError as e:
        return False, f"Line {e.lineno}: {e.msg}"
    except Exception as e:
        return False, str(e)


def find_python_files(root_dir: Path) -> List[Path]:
    """Find all Python files in the project."""
    exclude_dirs = {"venv", "__pycache__", ".git", "node_modules", ".pytest_cache"}
    python_files = []

    for py_file in root_dir.rglob("*.py"):
        # Skip files in excluded directories
        if any(excluded in str(py_file) for excluded in exclude_dirs):
            continue
        python_files.append(py_file)

    return python_files


def main():
    """Check all Python files in the project."""
    root_dir = Path(".")
    python_files = find_python_files(root_dir)

    print(f"🔍 Checking {len(python_files)} Python files for syntax errors...\n")

    errors = []
    for py_file in python_files:
        is_valid, error_msg = check_syntax(py_file)
        if not is_valid:
            errors.append((py_file, error_msg))
            print(f"❌ {py_file}")
            print(f"   {error_msg}")

    print(f"\n{'='*60}")
    if errors:
        print(f"❌ Found {len(errors)} files with syntax errors")
        print("\nFiles with errors:")
        for file_path, _ in errors:
            print(f"  - {file_path}")
        sys.exit(1)
    else:
        print("✅ All files have valid syntax!")
        sys.exit(0)


if __name__ == "__main__":
    main()
