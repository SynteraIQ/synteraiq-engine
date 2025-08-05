#!/usr/bin/env python3
"""Automatically fix common syntax errors in Python files."""

import ast
import re
from pathlib import Path
from typing import List, Tuple

import autopep8
import black


def fix_indentation_errors(content: str) -> str:
    """Fix common indentation errors."""
    lines = content.split("\n")
    fixed_lines = []
    in_class = False
    in_function = False
    expected_indent = 0

    for i, line in enumerate(lines):
        stripped = line.lstrip()
        current_indent = len(line) - len(stripped)

        # Track context
        if stripped.startswith("class "):
            in_class = True
            expected_indent = current_indent + 4
        elif stripped.startswith("def "):
            in_function = True
            expected_indent = current_indent + 4
        elif stripped.startswith(
            ("try:", "if ", "elif ", "else:", "for ", "while ", "with ")
        ):
            expected_indent = current_indent + 4
        elif stripped.startswith(("except", "finally")):
            # These should be at the same level as try
            if i > 0:
                for j in range(i - 1, -1, -1):
                    if lines[j].lstrip().startswith("try:"):
                        expected_indent = len(lines[j]) - len(lines[j].lstrip())
                        break

        # Fix empty function/class bodies
        if i > 0 and lines[i - 1].rstrip().endswith(":") and stripped == "":
            fixed_lines.append(" " * expected_indent + "pass")
        else:
            fixed_lines.append(line)

    return "\n".join(fixed_lines)


def fix_non_default_after_default(content: str) -> str:
    """Fix non-default argument follows default argument errors."""
    # This regex finds function definitions
    func_pattern = r"def\s+\w+\s*\((.*?)\):"

    def fix_params(match):
        params = match.group(1)
        if not params:
            return match.group(0)

        # Split parameters
        param_list = []
        current_param = ""
        paren_depth = 0

        for char in params:
            if char in "([{":
                paren_depth += 1
            elif char in ")]}":
                paren_depth -= 1
            elif char == "," and paren_depth == 0:
                param_list.append(current_param.strip())
                current_param = ""
                continue
            current_param += char

        if current_param.strip():
            param_list.append(current_param.strip())

        # Separate params with and without defaults
        with_defaults = []
        without_defaults = []

        for param in param_list:
            if "=" in param and "self" not in param:
                with_defaults.append(param)
            else:
                without_defaults.append(param)

        # Reorder: non-default first, then default
        reordered = without_defaults + with_defaults
        return f"def {match.group(0).split('(')[0].replace('def', '').strip()}({', '.join(reordered)}):"

    return re.sub(func_pattern, fix_params, content, flags=re.MULTILINE)


def fix_syntax_errors(file_path: Path) -> bool:
    """Try to automatically fix syntax errors in a file."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # Apply fixes
        content = fix_indentation_errors(content)
        content = fix_non_default_after_default(content)

        # Try autopep8
        try:
            content = autopep8.fix_code(content, options={"aggressive": 2})
        except:
            pass

        # Try black
        try:
            content = black.format_str(content, mode=black.FileMode())
        except:
            pass

        # Verify the fixed content
        try:
            ast.parse(content)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            return True
        except SyntaxError:
            return False

    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return False


def main():
    """Fix syntax errors in files."""
    files_with_errors = [
        "assistants/framework/registry.py",
        "api/capex_autofill.py",
        "api/services/integrations/schema_management_service.py",
        "api/services/integrations/file_processing_service.py",
        "api/services/integrations/schema_validator_service.py",
        "flow/temporal/python/workflows/capex_workflow.py",
    ]

    print("🔧 Attempting to fix syntax errors...\n")

    fixed = 0
    for file_path in files_with_errors:
        path = Path(file_path)
        if path.exists():
            print(f"Fixing {file_path}... ", end="")
            if fix_syntax_errors(path):
                print("✅")
                fixed += 1
            else:
                print("❌ (manual fix needed)")
        else:
            print(f"File not found: {file_path}")

    print(f"\n✅ Fixed {fixed}/{len(files_with_errors)} files automatically")
    print("Run the validation script again to check remaining errors")


if __name__ == "__main__":
    main()
