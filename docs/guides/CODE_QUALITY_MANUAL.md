# Code Quality Manual Steps

This guide provides manual commands for maintaining code quality without automated pre-commit hooks.

## Quick Reference

```bash
# Format all Python files
./venv/bin/black .

# Sort imports
./venv/bin/isort .

# Check syntax errors
./venv/bin/python scripts/validate_syntax.py

# Run all quality checks
./venv/bin/pre-commit run --all-files
```

## Detailed Steps

### 1. Python Code Formatting (Black)

Black is an opinionated code formatter that ensures consistent style.

```bash
# Format entire codebase
./venv/bin/black . --line-length 88

# Format specific file
./venv/bin/black api/main.py

# Check what would be changed (dry run)
./venv/bin/black . --check --diff

# Exclude directories
./venv/bin/black . --exclude="/(\.git|\.venv|venv|__pycache__|\.pytest_cache|node_modules)/"
```

### 2. Import Sorting (isort)

Ensures imports are organized and follow PEP8 standards.

```bash
# Sort imports in all files
./venv/bin/isort . --profile black --line-length 88

# Check import order without changing
./venv/bin/isort . --check-only --diff

# Sort imports in specific file
./venv/bin/isort api/main.py

# With proper exclusions
./venv/bin/isort . --skip venv --skip .venv --skip __pycache__ --skip .git --skip node_modules
```

### 3. Syntax Validation

Check for Python syntax errors before committing.

```bash
# Run custom syntax validator
./venv/bin/python scripts/validate_syntax.py

# Auto-fix common syntax errors
./venv/bin/python scripts/auto_fix_syntax.py

# Check specific file with Python AST
./venv/bin/python -m py_compile api/main.py
```

### 4. Style Checking (Flake8)

Check for style issues and common errors.

```bash
# Run flake8 on entire project
./venv/bin/flake8 . --config .flake8

# Run on specific file
./venv/bin/flake8 api/main.py

# Show statistics
./venv/bin/flake8 . --statistics

# Ignore specific warnings
./venv/bin/flake8 . --extend-ignore=E203,W503,D400,ANN101
```

### 5. Type Checking (mypy)

Static type checking for Python.

```bash
# Install mypy if not installed
./venv/bin/pip install mypy

# Run type checking
./venv/bin/mypy api/ --ignore-missing-imports

# Check specific file
./venv/bin/mypy api/main.py

# Install type stubs
./venv/bin/mypy --install-types
```

### 6. Security Scanning (Bandit)

Check for common security issues.

```bash
# Install bandit if not installed
./venv/bin/pip install bandit

# Scan entire project
./venv/bin/bandit -r api/ agents/ assistants/

# Exclude tests
./venv/bin/bandit -r . -x ./tests

# Generate detailed report
./venv/bin/bandit -r . -f json -o security_report.json
```

### 7. Requirements Management

Keep requirements.txt sorted and clean.

```bash
# Sort requirements.txt
sort -f requirements.txt -o requirements.txt

# Check for outdated packages
./venv/bin/pip list --outdated

# Generate requirements from current environment
./venv/bin/pip freeze > requirements.txt

# Install all requirements
./venv/bin/pip install -r requirements.txt
```

### 8. Documentation Checking

Ensure markdown files are properly formatted.

```bash
# Install markdownlint-cli
npm install -g markdownlint-cli

# Check markdown files
markdownlint '**/*.md' --ignore node_modules

# Auto-fix markdown issues
markdownlint '**/*.md' --ignore node_modules --fix
```

## Recommended Workflow

### Before Committing

1. **Format code**:
   ```bash
   ./venv/bin/black .
   ./venv/bin/isort .
   ```

2. **Validate syntax**:
   ```bash
   ./venv/bin/python scripts/validate_syntax.py
   ```

3. **Check for issues** (optional):
   ```bash
   ./venv/bin/flake8 . --statistics
   ```

### Quick All-in-One

Run this command to perform all essential checks:

```bash
# Create an alias in your shell profile
alias check-code='./venv/bin/black . && ./venv/bin/isort . && ./venv/bin/python scripts/validate_syntax.py'

# Or run manually
./venv/bin/black . && ./venv/bin/isort . && ./venv/bin/python scripts/validate_syntax.py
```

### Using Pre-commit Manually

Even with hooks disabled, you can still use pre-commit manually:

```bash
# Run all configured checks
./venv/bin/pre-commit run --all-files

# Run specific hook
./venv/bin/pre-commit run black --all-files
./venv/bin/pre-commit run isort --all-files
./venv/bin/pre-commit run flake8 --all-files

# Run on staged files only
./venv/bin/pre-commit run
```

## Helper Scripts

### Create a check script

Create `scripts/check_code.sh`:

```bash
#!/bin/bash
echo "🔧 Running code quality checks..."

echo "1️⃣ Formatting with Black..."
./venv/bin/black . --exclude="/(\.git|\.venv|venv|__pycache__|\.pytest_cache|node_modules)/"

echo "2️⃣ Sorting imports..."
./venv/bin/isort . --skip venv --skip .venv --skip __pycache__

echo "3️⃣ Validating syntax..."
./venv/bin/python scripts/validate_syntax.py

echo "✅ Code quality checks complete!"
```

Make it executable:
```bash
chmod +x scripts/check_code.sh
./scripts/check_code.sh
```

## Troubleshooting

### Black and isort conflicts

If Black and isort disagree on formatting:
```bash
# Use Black-compatible isort profile
./venv/bin/isort . --profile black
```

### Syntax errors after formatting

If Black introduces syntax errors:
```bash
# Validate syntax first
./venv/bin/python scripts/validate_syntax.py

# Then format
./venv/bin/black .

# Validate again
./venv/bin/python scripts/validate_syntax.py
```

### Large number of flake8 errors

Focus on critical issues first:
```bash
# Show only errors (not warnings)
./venv/bin/flake8 . --select=E,F

# Fix imports
./venv/bin/flake8 . --select=F401,F403
```

## VS Code Integration

Add to `.vscode/settings.json`:

```json
{
    "python.formatting.provider": "black",
    "python.formatting.blackArgs": ["--line-length=88"],
    "python.sortImports.args": ["--profile", "black"],
    "python.linting.enabled": true,
    "python.linting.flake8Enabled": true,
    "python.linting.flake8Args": ["--config", ".flake8"],
    "editor.formatOnSave": true,
    "python.linting.mypyEnabled": true
}
```

## Summary

These manual steps give you full control over code quality without automatic hooks. Run them as needed, especially before:
- Committing code
- Creating pull requests  
- Merging branches
- Releasing versions

The key tools are:
- **Black** - Code formatting
- **isort** - Import sorting
- **validate_syntax.py** - Syntax checking

Everything else is optional but recommended for maintaining high code quality.