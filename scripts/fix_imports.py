#!/usr/bin/env python3
"""Fix import order in all Python files using isort."""

import subprocess
import sys
from pathlib import Path


def fix_imports():
    """Run isort to fix import order in all Python files."""
    print("🔧 Fixing import order in Python files...\n")

    # Run isort with black-compatible profile
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "isort",
            ".",
            "--profile",
            "black",
            "--line-length",
            "88",
            "--skip",
            "venv",
            "--skip",
            ".venv",
            "--skip",
            "__pycache__",
            "--skip",
            ".git",
            "--skip",
            "node_modules",
            "--skip",
            ".pytest_cache",
            "--skip",
            "htmlcov",
            "--skip",
            ".mypy_cache",
            "--extend-skip",
            "migrations",
            "--diff",  # Show changes
            "--check-only",  # Don't modify files yet
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode == 0:
        print("✅ All imports are already properly sorted!")
        return

    print("Files that need import sorting:")
    print(result.stdout)

    # Ask for confirmation
    response = input("\nDo you want to apply these changes? (y/n): ")
    if response.lower() != "y":
        print("❌ Import fixing cancelled.")
        return

    # Apply the changes
    print("\n🔧 Applying import order fixes...")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "isort",
            ".",
            "--profile",
            "black",
            "--line-length",
            "88",
            "--skip",
            "venv",
            "--skip",
            ".venv",
            "--skip",
            "__pycache__",
            "--skip",
            ".git",
            "--skip",
            "node_modules",
            "--skip",
            ".pytest_cache",
            "--skip",
            "htmlcov",
            "--skip",
            ".mypy_cache",
            "--extend-skip",
            "migrations",
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode == 0:
        print("✅ Import order fixed successfully!")
    else:
        print(f"❌ Error fixing imports: {result.stderr}")
        sys.exit(1)


if __name__ == "__main__":
    fix_imports()
