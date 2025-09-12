#!/usr/bin/env python3
"""
Type checking script for modified files.
Runs pyright on git-modified files to catch type errors before commit.
"""

import subprocess
import sys
import json
from pathlib import Path
from typing import List, Set
import argparse

def get_git_modified_files(include_staged: bool = True, include_unstaged: bool = True) -> Set[str]:
    """Get list of modified Python files from git."""
    files = set()
    
    # Get staged files
    if include_staged:
        try:
            result = subprocess.run(
                ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
                capture_output=True,
                text=True,
                check=True
            )
            staged = result.stdout.strip().split('\n') if result.stdout.strip() else []
            files.update(f for f in staged if f.endswith('.py'))
        except subprocess.CalledProcessError:
            print("Warning: Could not get staged files")
    
    # Get unstaged files
    if include_unstaged:
        try:
            result = subprocess.run(
                ["git", "diff", "--name-only", "--diff-filter=ACM"],
                capture_output=True,
                text=True,
                check=True
            )
            unstaged = result.stdout.strip().split('\n') if result.stdout.strip() else []
            files.update(f for f in unstaged if f.endswith('.py'))
        except subprocess.CalledProcessError:
            print("Warning: Could not get unstaged files")
    
    # Filter out deleted files and non-Python files
    existing_files = {f for f in files if Path(f).exists()}
    
    return existing_files

def check_pyright_installed() -> bool:
    """Check if pyright is installed."""
    try:
        subprocess.run(["pyright", "--version"], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False

def install_pyright():
    """Install pyright using npm."""
    print("Installing pyright...")
    try:
        subprocess.run(["npm", "install", "-g", "pyright"], check=True)
        print("✅ Pyright installed successfully")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("❌ Failed to install pyright. Please install npm first or run: npm install -g pyright")
        return False

def run_pyright_on_files(files: List[str], verbose: bool = False) -> int:
    """Run pyright on specific files."""
    if not files:
        print("No Python files to check")
        return 0
    
    print(f"\n🔍 Type checking {len(files)} file(s)...\n")
    
    # Run pyright with JSON output for better parsing
    cmd = ["pyright", "--outputjson"] + list(files)
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False  # Don't raise on non-zero exit
        )
        
        # Parse JSON output
        try:
            output = json.loads(result.stdout)
            diagnostics = output.get("generalDiagnostics", [])
            
            if not diagnostics:
                print("✅ No type errors found!")
                return 0
            
            # Group errors by file
            errors_by_file = {}
            warnings_by_file = {}
            
            for diag in diagnostics:
                file_path = diag.get("file", "unknown")
                severity = diag.get("severity", "error")
                
                if severity == "error":
                    if file_path not in errors_by_file:
                        errors_by_file[file_path] = []
                    errors_by_file[file_path].append(diag)
                else:
                    if file_path not in warnings_by_file:
                        warnings_by_file[file_path] = []
                    warnings_by_file[file_path].append(diag)
            
            # Display errors
            if errors_by_file:
                print("❌ Type Errors Found:\n")
                for file_path, errors in errors_by_file.items():
                    print(f"  📄 {file_path}")
                    for error in errors:
                        line = error.get("range", {}).get("start", {}).get("line", 0) + 1
                        col = error.get("range", {}).get("start", {}).get("character", 0) + 1
                        msg = error.get("message", "Unknown error")
                        print(f"    Line {line}:{col} - {msg}")
                    print()
            
            # Display warnings if verbose
            if verbose and warnings_by_file:
                print("⚠️  Type Warnings:\n")
                for file_path, warnings in warnings_by_file.items():
                    print(f"  📄 {file_path}")
                    for warning in warnings:
                        line = warning.get("range", {}).get("start", {}).get("line", 0) + 1
                        col = warning.get("range", {}).get("start", {}).get("character", 0) + 1
                        msg = warning.get("message", "Unknown warning")
                        print(f"    Line {line}:{col} - {msg}")
                    print()
            
            # Summary
            total_errors = sum(len(errors) for errors in errors_by_file.values())
            total_warnings = sum(len(warnings) for warnings in warnings_by_file.values())
            
            print("=" * 60)
            print(f"Summary: {total_errors} error(s), {total_warnings} warning(s)")
            
            return 1 if errors_by_file else 0
            
        except json.JSONDecodeError:
            # Fallback to text output if JSON parsing fails
            print(result.stdout)
            return result.returncode
            
    except subprocess.CalledProcessError as e:
        print(f"❌ Error running pyright: {e}")
        return 1

def create_pyright_config():
    """Create a basic pyrightconfig.json if it doesn't exist."""
    config_path = Path("pyrightconfig.json")
    
    if not config_path.exists():
        config = {
            "venvPath": ".",
            "venv": "venv",
            "include": [
                "api_gateway",
                "core_platform",
                "assistants",
                "flow"
            ],
            "exclude": [
                "**/node_modules",
                "**/__pycache__",
                "**/.*",
                "venv",
                "build",
                "dist"
            ],
            "reportMissingImports": True,
            "reportMissingTypeStubs": False,
            "reportGeneralTypeIssues": "warning",
            "reportOptionalMemberAccess": "warning",
            "reportTypedDictNotRequiredAccess": "warning",
            "pythonVersion": "3.11",
            "pythonPlatform": "Darwin",
            "typeCheckingMode": "basic"
        }
        
        with open(config_path, 'w') as f:
            json.dump(config, f, indent=2)
        
        print("✅ Created pyrightconfig.json")
        return True
    return False

def main():
    parser = argparse.ArgumentParser(
        description="Run pyright type checking on modified files"
    )
    parser.add_argument(
        "--all", 
        action="store_true",
        help="Check all Python files, not just modified ones"
    )
    parser.add_argument(
        "--staged-only",
        action="store_true",
        help="Only check staged files"
    )
    parser.add_argument(
        "--unstaged-only",
        action="store_true",
        help="Only check unstaged files"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show warnings in addition to errors"
    )
    parser.add_argument(
        "--install",
        action="store_true",
        help="Install pyright if not found"
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="Specific files to check (overrides git detection)"
    )
    
    args = parser.parse_args()
    
    # Check if pyright is installed
    if not check_pyright_installed():
        if args.install:
            if not install_pyright():
                return 1
        else:
            print("❌ pyright is not installed.")
            print("Install it with: npm install -g pyright")
            print("Or run this script with --install flag")
            return 1
    
    # Create config if needed
    create_pyright_config()
    
    # Determine which files to check
    if args.files:
        # Use provided files
        files = [f for f in args.files if f.endswith('.py') and Path(f).exists()]
    elif args.all:
        # Check all Python files
        files = list(Path(".").glob("**/*.py"))
        files = [str(f) for f in files if "venv" not in str(f) and "__pycache__" not in str(f)]
    else:
        # Check modified files
        include_staged = not args.unstaged_only
        include_unstaged = not args.staged_only
        files = list(get_git_modified_files(include_staged, include_unstaged))
    
    if not files:
        print("No Python files to check")
        return 0
    
    # Sort files for consistent output
    files.sort()
    
    print(f"Files to check:")
    for f in files:
        print(f"  • {f}")
    
    # Run pyright
    return run_pyright_on_files(files, args.verbose)

if __name__ == "__main__":
    sys.exit(main())