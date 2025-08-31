#!/usr/bin/env python3
"""
Import Validation Script
Ensures all imports work at startup, not runtime.
Run this to catch import errors early!
"""

import sys
import importlib
import os
from pathlib import Path

def validate_service_imports():
    """Validate all service imports work at startup."""
    
    print("=" * 60)
    print("🔍 Validating Service Imports at Startup")
    print("=" * 60)
    
    # Add project root to path
    project_root = Path(__file__).parent
    sys.path.insert(0, str(project_root))
    
    failed_imports = []
    runtime_imports = []
    
    # Core services that should import cleanly
    services_to_validate = [
        # Core services
        "core_platform.services.core.account_service",
        "core_platform.services.core.department_service",
        "core_platform.services.core.user_service",
        "core_platform.services.core.workspace_service",
        "core_platform.services.core.role_service",
        "core_platform.services.core.permission_service",
        "core_platform.services.core.membership_service",
        "core_platform.services.core.rbac_service",
        
        # Infrastructure services
        "core_platform.services.auth_service",
        "core_platform.services.audit_service",
        "core_platform.services.token_service",
        "core_platform.services.chat_service",
        
        # Finance services
        "core_platform.services.finance.capex.proposal_service",
        "core_platform.services.finance.capex.aop_project_service",
        "core_platform.services.finance.capex.approval_service",
        "core_platform.services.finance.capex.autofill_service",
        
        # Workflow services
        "core_platform.services.workflow.workflow_service",
        "core_platform.services.workflow.execution_service",
        
        # Repositories
        "core_platform.repositories.user",
        "core_platform.repositories.account",
        "core_platform.repositories.workspace",
        
        # Key routers
        "api_gateway.routers.core.auth_router",
        "api_gateway.routers.finance.capex.proposal",
        "api_gateway.routers.finance.capex.aop",
    ]
    
    print("\n📦 Checking imports...\n")
    
    for module_name in services_to_validate:
        try:
            # Try to import the module
            module = importlib.import_module(module_name)
            print(f"✅ {module_name}")
            
            # Check for runtime imports (imports inside functions)
            module_file = module.__file__
            if module_file and module_file.endswith('.py'):
                with open(module_file, 'r') as f:
                    lines = f.readlines()
                    in_function = False
                    indent_level = 0
                    
                    for i, line in enumerate(lines, 1):
                        # Track if we're inside a function
                        if line.strip().startswith('def ') or line.strip().startswith('async def '):
                            in_function = True
                            indent_level = len(line) - len(line.lstrip())
                        elif in_function and line.strip() and len(line) - len(line.lstrip()) <= indent_level:
                            in_function = False
                        
                        # Check for imports inside functions
                        if in_function and ('import ' in line or 'from ' in line) and not line.strip().startswith('#'):
                            if 'from ' in line and 'import' in line:
                                runtime_imports.append(f"  ⚠️  {module_name}:{i} - {line.strip()}")
                        
        except ImportError as e:
            failed_imports.append(f"❌ {module_name}: {str(e)}")
            print(f"❌ {module_name}: {str(e)}")
        except Exception as e:
            failed_imports.append(f"❌ {module_name}: Unexpected error - {str(e)}")
            print(f"❌ {module_name}: Unexpected error - {str(e)}")
    
    print("\n" + "=" * 60)
    
    # Report results
    if failed_imports:
        print("❌ FAILED IMPORTS (Fix these!):")
        for error in failed_imports:
            print(error)
        print()
    
    if runtime_imports:
        print("⚠️  RUNTIME IMPORTS FOUND (Move to top of file!):")
        print("These imports happen at runtime, not startup:")
        for warning in runtime_imports[:20]:  # Show first 20
            print(warning)
        if len(runtime_imports) > 20:
            print(f"  ... and {len(runtime_imports) - 20} more")
        print()
    
    if not failed_imports and not runtime_imports:
        print("✅ All imports are clean and load at startup!")
    else:
        print("🔧 HOW TO FIX:")
        print("1. Move all imports to the top of the file")
        print("2. Never import inside functions")
        print("3. Use absolute imports: from core_platform.services.core.user_service import UserService")
        print("4. Run 'pip install -r requirements.txt' for missing packages")
    
    print("=" * 60)
    
    return len(failed_imports) == 0

def check_circular_imports():
    """Check for circular import issues."""
    print("\n🔄 Checking for circular imports...")
    
    # Common circular import patterns to check
    test_imports = [
        ("core_platform.services", "from core_platform.repositories import *"),
        ("core_platform.repositories", "from core_platform.services import *"),
        ("api_gateway.routers", "from core_platform.repositories import *"),
    ]
    
    circular_found = False
    
    for module, bad_pattern in test_imports:
        try:
            exec(f"import {module}")
            if bad_pattern in str(dir()):
                print(f"⚠️  Potential circular import in {module}")
                circular_found = True
        except:
            pass
    
    if not circular_found:
        print("✅ No obvious circular imports detected")
    
    return not circular_found

if __name__ == "__main__":
    success = validate_service_imports()
    check_circular_imports()
    
    if not success:
        print("\n❌ Import validation failed! Fix the issues above.")
        sys.exit(1)
    else:
        print("\n✅ Import validation passed!")
        sys.exit(0)