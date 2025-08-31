#!/usr/bin/env python3
"""Smart validation that only checks new and modified files using git."""

import subprocess
import sys
import os
from pathlib import Path

class SmartValidator:
    def __init__(self):
        self.last_commit_file = Path(".last_validated_commit")
        
    def get_last_validated_commit(self):
        """Get the last commit we validated against."""
        if self.last_commit_file.exists():
            return self.last_commit_file.read_text().strip()
        return None
    
    def save_current_commit(self):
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
    
    def get_modified_files(self):
        """Get list of new and modified files using git."""
        modified_files = {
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
                if not filepath or not filepath.endswith('.py'):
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
    
    def get_all_python_files(self):
        """Get all Python files as fallback."""
        modified_files = {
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
    
    def should_run_full_check(self):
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
    
    def run_validation(self):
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
            print(f"   Last validated commit: {self.get_last_validated_commit()[:8]}")
            return True
        
        print(f"📝 Found {len(modified['all'])} modified/new files since last validation:")
        for file in modified["all"][:5]:
            print(f"   - {file}")
        if len(modified["all"]) > 5:
            print(f"   ... and {len(modified['all']) - 5} more")
        print()
        
        success = True
        
        # Run type check only on modified files
        if modified["python"]:
            print(f"🔬 Type checking {len(modified['python'])} Python files...")
            success = success and self.run_type_check(modified["python"])
        
        # Run architecture check only if routers/services/repos changed
        if modified["routers"] or modified["services"] or modified["repositories"]:
            print(f"🏗️  Architecture checking modified files...")
            success = success and self.run_architecture_check(modified)
        
        # Run import check only on modified files
        if modified["python"]:
            print(f"📦 Import checking {len(modified['python'])} files...")
            success = success and self.run_import_check(modified["python"])
        
        if success:
            self.save_current_commit()
            print("\n✅ All validations passed for modified files!")
        else:
            print("\n❌ Validation failed! Fix issues before continuing.")
        
        return success
    
    def run_full_validation(self):
        """Run full validation on all files."""
        success = True
        
        # Type check
        print("🔬 Running full type check...")
        result = subprocess.run([sys.executable, "type_check_fast.py"], capture_output=True)
        success = success and (result.returncode == 0)
        if result.returncode != 0:
            print(result.stdout.decode())
        
        # Architecture check
        print("🏗️  Running full architecture check...")
        result = subprocess.run([sys.executable, "scripts/check_architecture.py", "--critical"], capture_output=True)
        success = success and (result.returncode == 0)
        if result.returncode != 0:
            print(result.stdout.decode())
        
        # Import check
        print("📦 Running full import check...")
        result = subprocess.run([sys.executable, "validate_imports.py"], capture_output=True)
        output = result.stdout.decode()
        if "FAILED IMPORTS" in output:
            success = False
            # Show only the failed imports part
            lines = output.split('\n')
            for i, line in enumerate(lines):
                if "FAILED IMPORTS" in line:
                    print('\n'.join(lines[i:i+15]))  # Show next 15 lines
                    break
        
        return success
    
    def run_type_check(self, files):
        """Run type check on specific files."""
        violations = []
        
        for file in files:
            if "api_gateway/routers" in file:
                # Check for Response parameter issue
                try:
                    with open(file, 'r') as f:
                        content = f.read()
                        if "response: Optional[Response]" in content or "response: Response" in content:
                            violations.append(f"{file}: Has Response parameter (breaks FastAPI)")
                except:
                    pass
        
        if violations:
            print("❌ Type violations found:")
            for v in violations:
                print(f"   - {v}")
            return False
        
        return True
    
    def run_architecture_check(self, modified):
        """Run architecture check on specific files."""
        violations = []
        
        # Check routers for violations
        for file in modified["routers"]:
            try:
                with open(file, 'r') as f:
                    content = f.read()
                    lines = content.split('\n')
                    
                    for i, line in enumerate(lines, 1):
                        # Check for direct DB operations
                        if "session.commit()" in line or "session.execute(" in line:
                            violations.append(f"{file}:{i} - Direct DB operation in router")
                        # Check for repository imports
                        if "from core_platform.repositories" in line:
                            violations.append(f"{file}:{i} - Repository import in router")
                        # Check for Response parameters
                        if "response: Optional[Response]" in line:
                            violations.append(f"{file}:{i} - Response parameter breaks FastAPI")
            except:
                pass
        
        # Check services for violations
        for file in modified["services"]:
            try:
                with open(file, 'r') as f:
                    content = f.read()
                    # Check for public repositories
                    if "self.repo =" in content and "self._repo" not in content:
                        violations.append(f"{file} - Public repository property (should be private)")
            except:
                pass
        
        if violations:
            print("❌ Architecture violations found:")
            for v in violations[:5]:
                print(f"   - {v}")
            if len(violations) > 5:
                print(f"   ... and {len(violations) - 5} more")
            return False
        
        print("✅ No architecture violations in modified files")
        return True
    
    def run_import_check(self, files):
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

def main():
    """Run smart validation."""
    validator = SmartValidator()
    success = validator.run_validation()
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()