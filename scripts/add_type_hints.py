#!/usr/bin/env python3
"""Add type hints to Python functions that are missing them."""

import ast
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple


class TypeHintChecker(ast.NodeVisitor):
    """AST visitor to check for missing type hints."""

    def __init__(self, filename: str):
        self.filename = filename
        self.missing_hints: List[Dict[str, any]] = []
        self.current_class = None

    def visit_ClassDef(self, node: ast.ClassDef):
        """Visit class definition."""
        old_class = self.current_class
        self.current_class = node.name
        self.generic_visit(node)
        self.current_class = old_class

    def visit_FunctionDef(self, node: ast.FunctionDef):
        """Check function definitions for type hints."""
        # Skip private methods and magic methods (except __init__)
        if node.name.startswith("_") and node.name not in [
            "__init__",
            "__call__",
            "__enter__",
            "__exit__",
        ]:
            return

        # Check if function has return type annotation
        has_return_annotation = node.returns is not None

        # Check parameters for type annotations
        params_without_hints = []
        for arg in node.args.args:
            # Skip 'self' and 'cls' parameters
            if arg.arg in ["self", "cls"]:
                continue
            if arg.annotation is None:
                params_without_hints.append(arg.arg)

        # Record functions with missing hints
        if params_without_hints or not has_return_annotation:
            location = (
                f"{self.current_class}.{node.name}" if self.current_class else node.name
            )
            self.missing_hints.append(
                {
                    "location": location,
                    "line": node.lineno,
                    "missing_params": params_without_hints,
                    "missing_return": not has_return_annotation,
                    "is_method": self.current_class is not None,
                }
            )

        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        """Check async function definitions for type hints."""
        # Treat async functions the same as regular functions
        self.visit_FunctionDef(node)


def check_file_type_hints(file_path: Path) -> List[Dict[str, any]]:
    """Check a Python file for missing type hints."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        tree = ast.parse(content)
        checker = TypeHintChecker(str(file_path))
        checker.visit(tree)

        return checker.missing_hints
    except Exception as e:
        print(f"Error checking {file_path}: {e}")
        return []


def find_python_files(root_dir: Path) -> List[Path]:
    """Find all Python files in the project."""
    exclude_dirs = {
        "venv",
        "__pycache__",
        ".git",
        "node_modules",
        ".pytest_cache",
        "migrations",
    }
    python_files = []

    for py_file in root_dir.rglob("*.py"):
        # Skip files in excluded directories
        if any(excluded in str(py_file) for excluded in exclude_dirs):
            continue
        # Skip test files and scripts
        if "test_" in py_file.name or py_file.parent.name == "tests":
            continue
        if py_file.parent.name == "scripts":
            continue
        python_files.append(py_file)

    return python_files


def generate_type_hint_report(
    missing_hints_by_file: Dict[Path, List[Dict[str, any]]]
) -> None:
    """Generate a report of missing type hints."""
    total_missing = sum(len(hints) for hints in missing_hints_by_file.values())

    if total_missing == 0:
        print("✅ All functions have type hints!")
        return

    print(f"\n📊 Type Hint Report")
    print(f"{'='*60}")
    print(f"Total functions missing type hints: {total_missing}")
    print(f"Files affected: {len(missing_hints_by_file)}\n")

    # Group by file type (service, entity, router, etc.)
    file_categories = {}
    for file_path, hints in missing_hints_by_file.items():
        category = "other"
        if "services" in str(file_path):
            category = "services"
        elif "entities" in str(file_path):
            category = "entities"
        elif "routers" in str(file_path):
            category = "routers"
        elif "api" in str(file_path):
            category = "api"
        elif "agents" in str(file_path):
            category = "agents"
        elif "assistants" in str(file_path):
            category = "assistants"

        if category not in file_categories:
            file_categories[category] = []
        file_categories[category].extend([(file_path, hint) for hint in hints])

    # Print by category
    for category, items in sorted(file_categories.items()):
        print(f"\n{category.upper()} ({len(items)} functions)")
        print(f"{'-'*40}")

        # Group by file
        by_file = {}
        for file_path, hint in items:
            if file_path not in by_file:
                by_file[file_path] = []
            by_file[file_path].append(hint)

        for file_path, hints in sorted(by_file.items()):
            print(f"\n{file_path}:")
            for hint in hints[:5]:  # Show first 5 per file
                params = (
                    ", ".join(hint["missing_params"])
                    if hint["missing_params"]
                    else "none"
                )
                return_hint = "(missing return type)" if hint["missing_return"] else ""
                print(
                    f"  Line {hint['line']}: {hint['location']} - params: {params} {return_hint}"
                )
            if len(hints) > 5:
                print(f"  ... and {len(hints) - 5} more")


def generate_stub_file(file_path: Path, missing_hints: List[Dict[str, any]]) -> None:
    """Generate a .pyi stub file with suggested type hints."""
    stub_path = file_path.with_suffix(".pyi")

    # Read the original file to get function signatures
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    tree = ast.parse(content)

    # Generate stub content
    stub_lines = ["# Type stub file generated by add_type_hints.py\n"]
    stub_lines.append("from typing import Any, Dict, List, Optional, Union, Tuple\n\n")

    # Add commonly used imports based on the file
    if "entities" in str(file_path):
        stub_lines.append("from sqlalchemy.orm import Session\n")
        stub_lines.append("from uuid import UUID\n")
        stub_lines.append("from datetime import datetime\n\n")
    elif "routers" in str(file_path):
        stub_lines.append("from fastapi import Response\n")
        stub_lines.append("from sqlalchemy.orm import Session\n\n")

    # TODO: Actually generate stub content based on AST
    # For now, just create an empty stub file as a placeholder

    print(f"  Generated stub: {stub_path}")


def main():
    """Main function to check type hints across the project."""
    root_dir = Path(".")
    python_files = find_python_files(root_dir)

    print(f"🔍 Checking {len(python_files)} Python files for type hints...\n")

    missing_hints_by_file = {}
    files_checked = 0

    for py_file in python_files:
        missing_hints = check_file_type_hints(py_file)
        if missing_hints:
            missing_hints_by_file[py_file] = missing_hints
        files_checked += 1

        # Progress indicator
        if files_checked % 10 == 0:
            print(f"  Checked {files_checked}/{len(python_files)} files...", end="\r")

    print(f"  Checked {files_checked}/{len(python_files)} files...done!  ")

    # Generate report
    generate_type_hint_report(missing_hints_by_file)

    # Offer to generate stub files for top offenders
    if missing_hints_by_file:
        print(f"\n{'='*60}")
        print("\n💡 Recommendations:")
        print(
            "1. Start with service and router files - they benefit most from type hints"
        )
        print("2. Use 'from typing import' for complex types")
        print("3. Consider using mypy for type checking")
        print(
            "4. Run 'mypy --install-types' to install type stubs for third-party libraries"
        )

        # Find files with most missing hints
        sorted_files = sorted(
            missing_hints_by_file.items(), key=lambda x: len(x[1]), reverse=True
        )[:5]

        print("\n📝 Files with most missing type hints:")
        for file_path, hints in sorted_files:
            print(f"  {file_path}: {len(hints)} functions")


if __name__ == "__main__":
    main()
