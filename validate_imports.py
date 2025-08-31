#!/usr/bin/env python3
"""Validate that all Python imports work correctly at startup."""

import sys
import importlib
import os
from pathlib import Path
import ast

def find_python_modules(base_path, package_prefix):
    """Dynamically find all Python modules in a directory."""
    modules = []
    base_dir = Path(base_path).resolve()
    
    if not base_dir.exists():
        return modules
    
    for py_file in base_dir.rglob("*.py"):
        # Skip test files and __pycache__
        if "__pycache__" in str(py_file) or "test_" in py_file.name:
            continue
        
        # Skip __init__.py files as they're imported with their package
        if py_file.name == "__init__.py":
            continue
            
        # Convert file path to module path
        # Start from project root
        project_root = Path.cwd()
        relative_path = py_file.relative_to(project_root)
        module_path = str(relative_path)[:-3].replace(os.sep, ".")
        
        # Skip migration files
        if "migrations" in module_path or "alembic" in module_path:
            continue
            
        modules.append(module_path)
    
    return modules

def validate_service_imports():
    """Dynamically validate all service imports based on actual files."""
    print("\n" + "=" * 60)
    print("🔍 Validating Service Imports at Startup")
    print("=" * 60)
    
    # Add project root to path
    project_root = Path(__file__).parent
    sys.path.insert(0, str(project_root))
    
    failed_imports = []
    runtime_imports = []
    
    print("\n📦 Discovering Python modules...")
    
    # Dynamically find all modules to validate
    modules_to_validate = []
    
    # Find all services
    modules_to_validate.extend(find_python_modules("core_platform/services", "core_platform.services"))
    
    # Find all routers
    modules_to_validate.extend(find_python_modules("api_gateway/routers", "api_gateway.routers"))
    
    # Find all repositories
    modules_to_validate.extend(find_python_modules("core_platform/repositories", "core_platform.repositories"))
    
    # Find all contracts
    modules_to_validate.extend(find_python_modules("api_gateway/contracts", "api_gateway.contracts"))
    
    print(f"  Found {len(modules_to_validate)} modules to validate")
    
    print("\n📦 Checking imports...")
    
    # Try importing each module
    for module_name in sorted(modules_to_validate):
        try:
            importlib.import_module(module_name)
            print(f"✅ {module_name}")
        except ImportError as e:
            failed_imports.append((module_name, str(e)))
            print(f"❌ {module_name}: {e}")
        except Exception as e:
            # Other exceptions like syntax errors
            failed_imports.append((module_name, f"Unexpected error - {e}"))
            print(f"❌ {module_name}: Unexpected error - {e}")
    
    # Check for runtime imports (imports inside functions)
    print("\n🔍 Checking for runtime imports...")
    for root, dirs, files in os.walk("core_platform"):
        # Skip test directories
        if "test" in root or "__pycache__" in root:
            continue
            
        for file in files:
            if file.endswith(".py"):
                filepath = os.path.join(root, file)
                try:
                    with open(filepath, 'r') as f:
                        tree = ast.parse(f.read())
                    
                    for node in ast.walk(tree):
                        # Check for imports inside functions
                        if isinstance(node, ast.FunctionDef):
                            for child in ast.walk(node):
                                if isinstance(child, (ast.Import, ast.ImportFrom)):
                                    line_no = child.lineno
                                    if isinstance(child, ast.Import):
                                        module = child.names[0].name
                                    else:
                                        module = child.module or ""
                                    runtime_imports.append(f"{filepath}:{line_no} - {module}")
                except:
                    pass  # Skip files with syntax errors
    
    print("\n" + "=" * 60)
    
    if failed_imports:
        print("❌ FAILED IMPORTS (Fix these!):")
        for module, error in failed_imports[:10]:  # Show first 10
            print(f"❌ {module}: {error}")
        if len(failed_imports) > 10:
            print(f"... and {len(failed_imports) - 10} more failed imports")
    
    if runtime_imports:
        print("\n⚠️  RUNTIME IMPORTS FOUND (Move to top of file!):")
        print("These imports happen at runtime, not startup:")
        for imp in runtime_imports[:5]:  # Show first 5
            print(f"  ⚠️  {imp}")
        if len(runtime_imports) > 5:
            print(f"  ... and {len(runtime_imports) - 5} more runtime imports")
        
        print("\n🔧 HOW TO FIX:")
        print("1. Move all imports to the top of the file")
        print("2. Never import inside functions")
        print("3. Use absolute imports: from core_platform.services.core.user_service import UserService")
        print("4. Run 'pip install -r requirements.txt' for missing packages")
    
    print("=" * 60)
    
    # Check for circular imports
    print("\n🔄 Checking for circular imports...")
    circular_found = check_circular_imports()
    
    success = len(failed_imports) == 0
    
    return success

def check_circular_imports():
    """Basic check for potential circular imports."""
    # This is a simple check - just looks for patterns that often cause circular imports
    circular_patterns = []
    
    # Check if services import from routers (should never happen)
    for root, dirs, files in os.walk("core_platform/services"):
        for file in files:
            if file.endswith(".py"):
                filepath = os.path.join(root, file)
                try:
                    with open(filepath, 'r') as f:
                        content = f.read()
                        if "from api_gateway.routers" in content:
                            circular_patterns.append(f"{filepath}: Service importing from routers")
                except:
                    pass
    
    if circular_patterns:
        print("⚠️  Potential circular import patterns found:")
        for pattern in circular_patterns:
            print(f"  - {pattern}")
        return True
    else:
        print("✅ No obvious circular imports detected")
        return False

if __name__ == "__main__":
    success = validate_service_imports()
    
    if not success:
        print("\n❌ Import validation failed! Fix the issues above.")
        sys.exit(1)
    else:
        print("\n✅ Import validation passed!")
        sys.exit(0)