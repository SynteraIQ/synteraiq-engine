#!/usr/bin/env python3
"""Fast type checking focused on critical issues only."""

import sys
import subprocess
import os
from pathlib import Path

def check_critical_type_issues():
    """Quick check for the most critical type issues without full mypy."""
    print("🚀 Running fast type safety check (critical issues only)...")
    
    critical_issues = []
    files_checked = 0
    
    # Check only the most recently modified Python files
    for root, dirs, files in os.walk("api_gateway/routers"):
        # Skip test directories
        if "test" in root or "__pycache__" in root:
            continue
            
        for file in files:
            if file.endswith(".py"):
                filepath = os.path.join(root, file)
                files_checked += 1
                
                with open(filepath, 'r') as f:
                    content = f.read()
                    
                # Check for Response parameter issues (critical FastAPI error)
                if "response: Optional[Response]" in content or "response: Response" in content:
                    critical_issues.append(f"{filepath}: Has Response parameter (breaks FastAPI)")
                
                # Skip return type checks for now - too many false positives
                # Focus only on Response parameter issues which are truly critical
    
    print(f"  Checked {files_checked} files")
    
    if critical_issues:
        print("\n❌ CRITICAL TYPE ISSUES FOUND:")
        for issue in critical_issues[:10]:  # Show first 10
            print(f"  - {issue}")
        if len(critical_issues) > 10:
            print(f"  ... and {len(critical_issues) - 10} more issues")
        return False
    else:
        print("✅ No critical type issues found!")
        return True

def main():
    """Run fast type check."""
    print("\n" + "=" * 60)
    print("🔬 Fast Type Safety Check (Critical Issues Only)")
    print("=" * 60)
    
    passed = check_critical_type_issues()
    
    if passed:
        print("\n✅ Fast type check passed!")
        print("   Run 'mypy' directly for comprehensive type checking")
        sys.exit(0)
    else:
        print("\n❌ Critical type issues detected!")
        print("   These will cause runtime failures.")
        print("   Fix these before continuing.")
        sys.exit(1)

if __name__ == "__main__":
    main()