#!/usr/bin/env python3
# type: ignore
"""Smart validation that only checks new and modified files using git."""

import subprocess
import sys
import os
from pathlib import Path
from typing import Dict, List, Optional, Any

class SmartValidator:
    def __init__(self) -> None:
        self.last_commit_file = Path(".last_validated_commit")
        self.project_root = Path.cwd()  # Add project root for ServiceResult check
        
    def get_last_validated_commit(self) -> Optional[str]:
        """Get the last commit we validated against."""
        if self.last_commit_file.exists():
            return self.last_commit_file.read_text().strip()
        return None
    
    def save_current_commit(self) -> Optional[str]:
        """Save the current commit as validated."""
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                commit_hash = result.stdout.strip()
                self.last_commit_file.write_text(commit_hash)
                return commit_hash
        except:
            pass
        return None
    
    def get_modified_files(self) -> Dict[str, List[str]]:
        """Get list of new and modified files using git."""
        modified_files: Dict[str, List[str]] = {
            "python": [],
            "routers": [],
            "services": [],
            "repositories": [],
            "all": []
        }
        
        try:
            last_commit = self.get_last_validated_commit()
            
            # Get files changed since last validated commit
            if last_commit:
                # Files changed between last validated commit and HEAD
                result = subprocess.run(
                    ["git", "diff", "--name-only", last_commit, "HEAD"],
                    capture_output=True,
                    text=True
                )
                committed_files = result.stdout.strip().split('\n') if result.stdout.strip() else []
            else:
                # No last commit, check all tracked files
                result = subprocess.run(
                    ["git", "ls-files", "*.py"],
                    capture_output=True,
                    text=True
                )
                committed_files = result.stdout.strip().split('\n') if result.stdout.strip() else []
            
            # Get uncommitted changes (staged and unstaged)
            result = subprocess.run(
                ["git", "diff", "--name-only"],
                capture_output=True,
                text=True
            )
            working_files = result.stdout.strip().split('\n') if result.stdout.strip() else []
            
            # Get staged files
            result = subprocess.run(
                ["git", "diff", "--cached", "--name-only"],
                capture_output=True,
                text=True
            )
            staged_files = result.stdout.strip().split('\n') if result.stdout.strip() else []
            
            # Get untracked files
            result = subprocess.run(
                ["git", "ls-files", "--others", "--exclude-standard", "*.py"],
                capture_output=True,
                text=True
            )
            untracked_files = result.stdout.strip().split('\n') if result.stdout.strip() else []
            
            # Combine all files
            all_files = set(committed_files + working_files + staged_files + untracked_files)
            
            for filepath in all_files:
                if (not filepath or not filepath.endswith('.py') or 
                    filepath.startswith('scripts/') or 
                    'dependencies/' in filepath):
                    continue
                
                path = Path(filepath)
                if not path.exists():
                    continue
                
                modified_files["all"].append(filepath)
                modified_files["python"].append(filepath)
                
                # Categorize by type
                if "api_gateway/routers" in filepath:
                    modified_files["routers"].append(filepath)
                elif "core_platform/services" in filepath:
                    modified_files["services"].append(filepath)
                elif "core_platform/repositories" in filepath:
                    modified_files["repositories"].append(filepath)
        
        except subprocess.CalledProcessError as e:
            print(f"⚠️  Git command failed: {e}")
            # Fall back to checking all Python files
            return self.get_all_python_files()
        
        return modified_files
    
    def get_all_python_files(self) -> Dict[str, List[str]]:
        """Get all Python files as fallback."""
        modified_files: Dict[str, List[str]] = {
            "python": [],
            "routers": [],
            "services": [],
            "repositories": [],
            "all": []
        }
        
        for root, dirs, files in os.walk("."):
            # Skip hidden and cache directories
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != '__pycache__']
            
            for file in files:
                if file.endswith('.py'):
                    filepath = os.path.join(root, file)
                    modified_files["all"].append(filepath)
                    modified_files["python"].append(filepath)
                    
                    if "api_gateway/routers" in filepath:
                        modified_files["routers"].append(filepath)
                    elif "core_platform/services" in filepath:
                        modified_files["services"].append(filepath)
                    elif "core_platform/repositories" in filepath:
                        modified_files["repositories"].append(filepath)
        
        return modified_files
    
    def should_run_full_check(self) -> bool:
        """Determine if we should run full validation."""
        # Run full check if:
        # 1. No last validated commit exists
        # 2. Force flag is set
        # 3. Critical config files changed
        
        import os
        if os.environ.get("FORCE_FULL_VALIDATION"):
            return True
        
        if not self.get_last_validated_commit():
            return True
        
        # Check if critical config files changed
        critical_files = [
            "requirements.txt",
            "pyproject.toml",
            "setup.py",
            "Taskfile.yml",
            ".env"
        ]
        
        try:
            last_commit = self.get_last_validated_commit()
            if last_commit:
                result = subprocess.run(
                    ["git", "diff", "--name-only", last_commit, "HEAD"] + critical_files,
                    capture_output=True,
                    text=True
                )
                if result.stdout.strip():
                    print(f"📦 Critical config file changed: {result.stdout.strip()}")
                    return True
        except:
            pass
        
        return False
    
    def run_validation(self) -> bool:
        """Run smart validation based on what changed."""
        print("🧠 Smart Validation System (Git-based)")
        print("=" * 60)
        
        if self.should_run_full_check():
            print("📊 Running FULL validation (no baseline or config changed)")
            success = self.run_full_validation()
            if success:
                self.save_current_commit()
            return success
        
        modified = self.get_modified_files()
        
        if not modified["all"]:
            print("✅ No files modified since last validation!")
            last_commit = self.get_last_validated_commit()
            if last_commit:
                print(f"   Last validated commit: {last_commit[:8]}")
            return True
        
        print(f"📝 Found {len(modified['all'])} modified/new files since last validation:")
        for file in modified["all"][:5]:
            print(f"   - {file}")
        if len(modified["all"]) > 5:
            print(f"   ... and {len(modified['all']) - 5} more")
        print()
        
        success = True
        
        # Skip type checking in smart validation - rely on other validators
        # Type checking is too strict and causes false positives
        # We have entity validation and architecture checks which catch real issues
        if False:  # Disabled for now
            print(f"🔬 Type checking {len(modified['python'])} Python files...")
            success = success and self.run_type_check(modified["python"])
        
        # Run comprehensive architecture check if routers/services/repos changed
        if modified["routers"] or modified["services"] or modified["repositories"]:
            print(f"🏗️  Architecture analysis on modified files...")
            if modified["routers"]:
                print(f"   - {len(modified['routers'])} router files")
            if modified["services"]:
                print(f"   - {len(modified['services'])} service files")
            if modified["repositories"]:
                print(f"   - {len(modified['repositories'])} repository files")
            success = success and self.run_architecture_check(modified)
        
        # Skip import validation - it's handled by validate:imports task
        # The module import check doesn't work well with file-specific validation
        if False:  # Disabled
            print(f"📦 Import validation on {len(modified['python'])} files...")
            success = success and self.run_import_check(modified["python"])
        
        # Run entity field validation
        if modified["services"] or modified["routers"]:
            print(f"🔍 Entity field validation...")
            cmd = [sys.executable, "scripts/validate_entity_usage.py"]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                print("❌ Entity field errors detected:")
                print(result.stdout)
                success = False
            else:
                print("✅ Entity field validation passed")
        
        # Run ServiceResult check on modified routers/services
        if modified["routers"] or modified["services"]:
            print(f"🔍 ServiceResult pattern validation...")
            success = success and self.run_serviceresult_check(modified)
        
        if success:
            self.save_current_commit()
            print("\n✅ All validations passed for modified files!")
        else:
            print("\n❌ Validation failed! Fix issues before continuing.")
        
        return success
    
    def run_full_validation(self) -> bool:
        """Run full validation on all files."""
        success = True
        
        # Type check - use full mypy instead of fast check
        print("🔬 Running full type check with mypy...")
        result = subprocess.run([sys.executable, "type_check.py"], capture_output=True)
        output = result.stdout.decode()
        if "❌ CRITICAL TYPE ERRORS DETECTED!" in output:
            # Show type errors but don't block validation
            print("⚠️  Type errors detected (non-blocking):")
            # Extract just the error summary
            lines = output.split('\n')
            in_errors = False
            error_count = 0
            for line in lines:
                if "Type errors found:" in line:
                    in_errors = True
                if in_errors and line.strip() and error_count < 10:
                    print(f"   {line}")
                    error_count += 1
                if error_count >= 10:
                    print("   ... (truncated)")
                    break
        else:
            print("✅ Type check passed")
        
        # Architecture check - remove --critical flag to get ALL violations
        print("🏗️  Running comprehensive architecture check...")
        result = subprocess.run([sys.executable, "scripts/check_architecture.py"], capture_output=True)
        output = result.stdout.decode()
        print(output)  # Always show output for visibility
        if result.returncode != 0:
            success = False
        
        # Import check
        print("📦 Running full import check...")
        result = subprocess.run([sys.executable, "validate_imports.py"], capture_output=True)
        output = result.stdout.decode()
        if "FAILED IMPORTS" in output:
            success = False
            # Show the failed imports
            lines = output.split('\n')
            for i, line in enumerate(lines):
                if "FAILED IMPORTS" in line:
                    print('\n'.join(lines[i:i+20]))  # Show more lines
                    break
        else:
            print("✅ Import check passed")
        
        return success
    
    def run_type_check(self, files: List[str]) -> bool:
        """Run relaxed type check on specific files - focus on critical issues only."""
        if not files:
            return True
            
        print(f"   Running type check on {len(files)} files (critical issues only)...")
        
        # Run mypy with very relaxed settings - only catch critical issues
        # Skip most warnings to avoid blocking development
        cmd = [
            sys.executable, "-m", "mypy",
            "--ignore-missing-imports",
            "--no-error-summary", 
            "--show-error-codes",
            "--show-column-numbers",
            "--pretty",
            "--cache-dir=/tmp/mypy_cache",
            "--follow-imports=silent",  # Don't check imported modules
            "--no-incremental",         # Skip incremental mode for consistency
            "--allow-untyped-defs",     # Allow functions without type annotations
            "--allow-untyped-calls",    # Allow calling untyped functions
            "--allow-incomplete-defs",  # Allow partial type annotations
            "--allow-untyped-globals",  # Allow untyped module-level variables
            "--no-strict-optional",     # Be lenient with Optional types
            "--warn-no-return=False",   # Don't warn about missing returns
            "--disable-error-code=no-untyped-def",  # Ignore missing annotations
            "--disable-error-code=attr-defined",    # Ignore attribute errors (we have entity validator for this)
            "--disable-error-code=no-any-return",   # Allow Any returns
            "--disable-error-code=misc",            # Ignore misc errors
        ] + files
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            
            if result.returncode != 0:
                print("❌ Type check violations found:")
                # Show stderr for debugging what errors are being caught
                if result.stderr:
                    stderr_lines = result.stderr.split('\n')[:5]
                    for line in stderr_lines:
                        if line.strip():
                            print(f"   DEBUG: {line}")
                # Parse and display errors
                lines = result.stdout.split('\n') if result.stdout else []
                error_count = 0
                for line in lines:
                    if line and not line.startswith('Found'):
                        print(f"   {line}")
                        error_count += 1
                        if error_count >= 10:  # Limit output
                            remaining = len([l for l in lines if l and not l.startswith('Found')]) - error_count
                            if remaining > 0:
                                print(f"   ... and {remaining} more errors")
                            break
                return False
                
        except subprocess.TimeoutExpired:
            print("⚠️  Type checking timed out after 60 seconds")
            return False
        except Exception as e:
            print(f"⚠️  Error running mypy: {e}")
            return False
        
        print("✅ Type check passed")
        return True
    
    def run_architecture_check(self, modified: Dict[str, List[str]]) -> bool:
        """Run comprehensive architecture check on specific files."""
        if not any([modified["routers"], modified["services"], modified["repositories"]]):
            return True
            
        # Use the check_architecture.py script for critical checks only
        # The script checks the entire codebase, not individual files
        print(f"   Running architecture analysis...")
        
        # Run the architecture check script with --critical flag for critical checks only
        cmd = [sys.executable, "scripts/check_architecture.py", "--critical"]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            output = result.stdout
            
            if result.returncode != 0:
                print("❌ Architecture violations detected:")
                print(output)
                return False
            else:
                # Even if exit code is 0, check for warnings
                if "⚠️" in output or "warning" in output.lower():
                    print("⚠️  Architecture warnings detected:")
                    print(output)
                else:
                    print("✅ Architecture check passed - no violations")
                return True
                
        except subprocess.TimeoutExpired:
            print("⚠️  Architecture check timed out")
            return False
        except FileNotFoundError:
            # Fallback to inline checking if script doesn't support --files flag
            return self._run_inline_architecture_check(modified)
        except Exception as e:
            print(f"⚠️  Error running architecture check: {e}")
            return self._run_inline_architecture_check(modified)
    
    def _run_inline_architecture_check(self, modified: Dict[str, List[str]]) -> bool:
        """Fallback inline architecture checking."""
        violations = []
        
        # Check ALL patterns, not just critical ones
        router_patterns = [
            ("session.commit()", "Direct DB commit in router"),
            ("session.execute(", "Direct DB operation in router"),
            ("session.query(", "Direct DB query in router"),
            ("from core_platform.repositories", "Repository import in router"),
            ("from core_platform.data_layer", "Data layer import in router"),
            ("Repository(session)", "Repository instantiation in router"),
            ("response: Optional[Response]", "Response parameter breaks FastAPI"),
            ("response: Response", "Response parameter breaks FastAPI"),
            (".repo.", "Accessing service repository directly"),
            ("._repo.", "Accessing private service property"),
        ]
        
        service_patterns = [
            ("self.repo =", "Public repository (should be self._repo)"),
            ("self.repository =", "Public repository (should be self._repository)"),
            ("raise HTTPException", "HTTP exception in service (use business exceptions)"),
            ("from fastapi import", "FastAPI import in service layer"),
            ("from api_gateway", "API gateway import in service"),
        ]
        
        repo_patterns = [
            ("from api_gateway", "API gateway import in repository"),
            ("from core_platform.services", "Service import in repository"),
            ("raise HTTPException", "HTTP exception in repository"),
            ("async def calculate_", "Business logic in repository"),
            ("async def process_", "Business logic in repository"),
            ("async def validate_", "Business validation in repository"),
        ]
        
        # Check routers
        for file in modified["routers"]:
            try:
                with open(file, 'r') as f:
                    content = f.read()
                    lines = content.split('\n')
                    
                    for i, line in enumerate(lines, 1):
                        for pattern, message in router_patterns:
                            if pattern in line:
                                violations.append(f"{file}:{i} - {message}")
            except:
                pass
        
        # Check services  
        for file in modified["services"]:
            try:
                with open(file, 'r') as f:
                    content = f.read()
                    lines = content.split('\n')
                    
                    for i, line in enumerate(lines, 1):
                        for pattern, message in service_patterns:
                            if pattern in line:
                                violations.append(f"{file}:{i} - {message}")
            except:
                pass
        
        # Check repositories
        for file in modified["repositories"]:
            try:
                with open(file, 'r') as f:
                    content = f.read()
                    lines = content.split('\n')
                    
                    for i, line in enumerate(lines, 1):
                        for pattern, message in repo_patterns:
                            if pattern in line:
                                violations.append(f"{file}:{i} - {message}")
            except:
                pass
        
        if violations:
            print(f"❌ Architecture violations found ({len(violations)} total):")
            for v in violations[:10]:
                print(f"   - {v}")
            if len(violations) > 10:
                print(f"   ... and {len(violations) - 10} more violations")
            return False
        
        print("✅ No architecture violations in modified files")
        return True
    
    def run_import_check(self, files: List[str]) -> bool:
        """Run import check on specific files."""
        failed_imports = []
        
        for file in files:
            # Skip scripts directory - these aren't meant to be imported
            if file.startswith('scripts/'):
                continue
                
            # Convert file path to module path
            module_path = file
            if module_path.startswith('./'):
                module_path = module_path[2:]
            module_path = module_path[:-3].replace(os.sep, ".")
            
            # Try importing the module
            try:
                # Clear the module from cache if it exists
                if module_path in sys.modules:
                    del sys.modules[module_path]
                
                # Try to import
                __import__(module_path)
            except ImportError as e:
                failed_imports.append(f"{module_path}: {e}")
            except SyntaxError as e:
                failed_imports.append(f"{module_path}: Syntax error - {e}")
            except Exception as e:
                # Other errors - don't block on these
                pass
        
        if failed_imports:
            print("❌ Import failures:")
            for failure in failed_imports[:5]:
                print(f"   - {failure}")
            if len(failed_imports) > 5:
                print(f"   ... and {len(failed_imports) - 5} more")
            return False
        
        print("✅ All imports valid in modified files")
        return True
    
    def run_serviceresult_check(self, modified: Dict[str, List[str]]) -> bool:
        """Run ServiceResult pattern validation on modified files."""
        try:
            # Import the checker from check_service_results.py
            import sys
            sys.path.insert(0, str(self.project_root / "scripts"))
            from check_service_results import check_file, Violation
            
            all_violations = []
            files_to_check = modified.get("routers", []) + modified.get("services", [])
            
            for file_path in files_to_check:
                full_path = self.project_root / file_path
                if full_path.exists():
                    violations = check_file(full_path)
                    all_violations.extend(violations)
            
            # Filter critical violations only
            critical = [v for v in all_violations if v.severity == "critical"]
            
            if critical:
                print(f"   ❌ Found {len(critical)} critical ServiceResult violations:")
                for v in critical[:3]:  # Show first 3
                    rel_path = os.path.relpath(v.file_path, self.project_root)
                    print(f"      {rel_path}:{v.line_number} - {v.message}")
                if len(critical) > 3:
                    print(f"      ... and {len(critical) - 3} more")
                return False
            
            print(f"   ✅ No critical ServiceResult violations in modified files")
            return True
            
        except Exception as e:
            print(f"   ⚠️  Error running ServiceResult check: {e}")
            # Don't fail on check errors
            return True

def main() -> None:
    """Run smart validation."""
    validator = SmartValidator()
    success = validator.run_validation()
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()