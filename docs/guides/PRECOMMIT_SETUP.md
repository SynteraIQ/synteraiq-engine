# Pre-commit Hooks Setup

Pre-commit hooks have been configured for this project to ensure code quality and consistency.

## Installation

Pre-commit is already installed in the virtual environment. The hooks are configured in `.pre-commit-config.yaml`.

```bash
# Install hooks (already done)
./venv/bin/pre-commit install

# Run on all files
./venv/bin/pre-commit run --all-files

# Run specific hooks
./venv/bin/pre-commit run black --all-files
./venv/bin/pre-commit run isort --all-files
```

## Configured Hooks

1. **black** - Python code formatter
2. **isort** - Import sorter
3. **flake8** - Style checker (configured with `.flake8`)
4. **mypy** - Type checker
5. **bandit** - Security scanner
6. **check-ast** - Python syntax validator
7. **check-yaml** - YAML syntax checker
8. **check-json** - JSON syntax checker
9. **end-of-file-fixer** - Ensures files end with newline
10. **trailing-whitespace** - Removes trailing whitespace
11. **check-merge-conflict** - Checks for merge conflict markers
12. **sqlfluff** - SQL formatter and linter
13. **markdownlint** - Markdown formatter
14. **validate-python-syntax** - Custom syntax validator
15. **check-requirements** - Ensures requirements.txt is sorted

## Skipping Hooks

If you need to commit without running hooks (not recommended):

```bash
git commit --no-verify
```

## Common Issues

### Flake8 Errors

Many docstring and type annotation warnings are currently suppressed in `.flake8`. These should be gradually fixed.

### Long Lines

Some files have lines exceeding 88 characters. These should be wrapped or refactored.

### SQL Issues

The `scripts/db/init-db.sql` file has some formatting issues that sqlfluff cannot auto-fix.

## Next Steps

1. Fix remaining flake8 warnings
2. Add type hints to all functions
3. Update docstrings to Google style
4. Fix long lines in agent files
5. Clean up unused imports

The pre-commit hooks will help maintain code quality going forward!
