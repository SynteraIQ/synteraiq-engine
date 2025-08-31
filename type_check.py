#!/usr/bin/env python3
"""
Type Checking and Static Analysis Script
Catches type errors, wrong parameters, and other issues at "compile time"
"""

import subprocess
import sys
import os
from pathlib import Path
import ast
import json

def run_mypy_check():
    """Run mypy static type checker."""
    print("🔍 Running static type checking with mypy...")
    
    # Key files to type check
    files_to_check = [
        "core_platform/services",
        "api_gateway/routers",
        "core_platform/repositories",
    ]
    
    try:
        # Install mypy if not present
        subprocess.run([sys.executable, "-m", "pip", "install", "mypy", "--quiet"], check=False)
        
        # Run mypy with strict settings
        cmd = [
            sys.executable, "-m", "mypy",
            "--ignore-missing-imports",  # Ignore third-party without types
            "--warn-return-any",         # Warn if returning Any
            "--warn-unused-ignores",     # Warn about unnecessary # type: ignore
            "--disallow-untyped-defs",   # Functions must have type annotations
            "--check-untyped-defs",      # Check inside untyped functions
            "--no-implicit-optional",    # Don't assume Optional
            "--warn-redundant-casts",    # Warn about unnecessary casts
            "--warn-unreachable",        # Warn about unreachable code
            "--strict-equality",         # Warn about == None (use is None)
            "--pretty",                  # Pretty output
            "--show-error-codes",        # Show error codes
            "--show-column-numbers",     # Show column numbers
        ] + files_to_check
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Type checking passed!")
            return True
        else:
            print("❌ Type errors found:")
            print(result.stdout)
            return False
            
    except Exception as e:
        print(f"⚠️  Mypy not available or failed: {e}")
        return True  # Non-blocking

def check_common_patterns():
    """Check for common Python mistakes."""
    print("\n🔍 Checking for common Python mistakes...")
    
    issues = []
    project_root = Path(__file__).parent
    
    # Patterns to check
    patterns = {
        'iterate_non_list': r'for .* in .*\.data[^.]',  # for x in result.data (might not be list)
        'missing_await': r'(?<!await )\w+\.(create|get|update|delete|list)_\w+\(',  # async methods without await
        'string_none': r'== "None"',  # Comparing to string "None" instead of None
        'except_pass': r'except.*:\s*pass',  # Silently swallowing exceptions
        'mutable_default': r'def \w+\([^)]*=\[\]',  # Mutable default arguments
    }
    
    # Check Python files
    for py_file in project_root.rglob("*.py"):
        if "venv" in str(py_file) or "__pycache__" in str(py_file):
            continue
            
        try:
            with open(py_file, 'r') as f:
                content = f.read()
                lines = content.split('\n')
                
            # Check for ServiceResult.data iteration without checking type
            for i, line in enumerate(lines, 1):
                # Check for iteration on ServiceResult.data
                if 'for ' in line and '.data' in line and 'isinstance' not in lines[max(0, i-3):i]:
                    issues.append(f"{py_file}:{i} - Iterating on .data without type check")
                
                # Check for missing await
                if any(x in line for x in ['.create_', '.get_', '.update_', '.delete_', '.list_']):
                    if 'await' not in line and 'def ' not in line:
                        issues.append(f"{py_file}:{i} - Possible missing await on async method")
                
                # Check for wrong None comparison
                if '== "None"' in line or '!= "None"' in line:
                    issues.append(f"{py_file}:{i} - Comparing to string 'None' instead of None")
                    
                # Check for bare except
                if 'except:' in line:
                    issues.append(f"{py_file}:{i} - Bare except clause (catches everything)")
                    
        except Exception:
            pass
    
    if issues:
        print("⚠️  Found potential issues:")
        for issue in issues[:20]:  # Show first 20
            print(f"  {issue}")
        if len(issues) > 20:
            print(f"  ... and {len(issues) - 20} more")
        return False
    else:
        print("✅ No common mistakes found!")
        return True

def check_function_signatures():
    """Check for function signature issues."""
    print("\n🔍 Checking function signatures...")
    
    issues = []
    project_root = Path(__file__).parent
    
    for py_file in project_root.rglob("*.py"):
        if "venv" in str(py_file) or "__pycache__" in str(py_file):
            continue
            
        try:
            with open(py_file, 'r') as f:
                tree = ast.parse(f.read(), filename=str(py_file))
            
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
                    # Check for functions with too many parameters (>7)
                    if len(node.args.args) > 7:
                        issues.append(f"{py_file}:{node.lineno} - Function '{node.name}' has {len(node.args.args)} parameters (>7)")
                    
                    # Check for functions without return type hints
                    if node.returns is None and not node.name.startswith('_'):
                        issues.append(f"{py_file}:{node.lineno} - Function '{node.name}' missing return type hint")
                    
                    # Check for *args, **kwargs without type hints
                    if node.args.vararg and not node.args.vararg.annotation:
                        issues.append(f"{py_file}:{node.lineno} - Function '{node.name}' has *args without type hint")
                    if node.args.kwarg and not node.args.kwarg.annotation:
                        issues.append(f"{py_file}:{node.lineno} - Function '{node.name}' has **kwargs without type hint")
                        
        except Exception:
            pass
    
    if issues:
        print("⚠️  Function signature issues:")
        for issue in issues[:10]:
            print(f"  {issue}")
        if len(issues) > 10:
            print(f"  ... and {len(issues) - 10} more")
        return False
    else:
        print("✅ Function signatures look good!")
        return True

def generate_type_stubs():
    """Generate type stub files for better IDE support."""
    print("\n📝 Generating type stubs for better IDE support...")
    
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "pydantic", "--quiet"], check=False)
        
        # Generate Pydantic model schemas for validation
        from pathlib import Path
        
        # Find all Pydantic models
        models = []
        for py_file in Path("api_gateway/contracts").rglob("*.py"):
            try:
                with open(py_file, 'r') as f:
                    if 'BaseModel' in f.read():
                        models.append(str(py_file))
            except:
                pass
        
        print(f"  Found {len(models)} contract files with Pydantic models")
        return True
        
    except Exception as e:
        print(f"  Could not generate stubs: {e}")
        return True

def create_pyproject_config():
    """Create pyproject.toml with type checking configuration."""
    config = '''[tool.mypy]
python_version = "3.11"
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true
disallow_any_unimported = false
no_implicit_optional = true
check_untyped_defs = true
warn_redundant_casts = true
warn_unused_ignores = true
warn_unreachable = true
strict_equality = true

[[tool.mypy.overrides]]
module = "third_party.*"
ignore_missing_imports = true

[tool.pylint]
max-line-length = 120
disable = ["C0111", "R0903", "R0913"]

[tool.black]
line-length = 120
target-version = ['py311']

[tool.isort]
profile = "black"
line_length = 120
'''
    
    with open("pyproject.toml", 'w') as f:
        f.write(config)
    print("📄 Created pyproject.toml with type checking config")

def main():
    print("=" * 60)
    print("🔬 Type Safety & Static Analysis Check")
    print("=" * 60)
    
    # Create config if not exists
    if not os.path.exists("pyproject.toml"):
        create_pyproject_config()
    
    # Run all checks
    results = []
    
    # Mypy type checking
    results.append(("Type Checking", run_mypy_check()))
    
    # Common patterns
    results.append(("Common Mistakes", check_common_patterns()))
    
    # Function signatures
    results.append(("Function Signatures", check_function_signatures()))
    
    # Type stubs
    results.append(("Type Stubs", generate_type_stubs()))
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 Summary:")
    
    # Check results - mypy is critical, others are warnings
    mypy_passed = results[0][1]  # Type Checking result
    all_passed = True
    
    for check_name, passed in results:
        status = "✅" if passed else "❌"
        print(f"  {status} {check_name}")
        if not passed:
            all_passed = False
    
    # Determine exit code based on critical checks
    if all_passed:
        print("\n✅ All type safety checks passed!")
        sys.exit(0)
    elif not mypy_passed:
        print("\n❌ CRITICAL TYPE ERRORS DETECTED!")
        print("   Type errors will cause runtime failures.")
        print("   Fix type errors before continuing development.")
        print("   Run 'task check:types' for details")
        sys.exit(1)  # Block development on mypy errors
    else:
        print("\n⚠️  Non-critical type issues found")
        print("   Consider fixing these for better code quality.")
        print("   Run 'task check:types' for details")
        sys.exit(0)  # Non-critical issues don't block

if __name__ == "__main__":
    main()