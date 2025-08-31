#!/usr/bin/env python3
"""
Critical Architecture Compliance Checker for SynteraIQ Engine

Focuses only on CRITICAL violations that break clean architecture:
1. Direct DB operations in routers (CRITICAL - blocks dev)
2. Repository imports in routers (CRITICAL - blocks dev)  
3. Service internal access from routers (CRITICAL - blocks dev)

Warns about but doesn't block on service-level issues like public repositories.

Returns exit code 0 if no critical violations, 1 if critical violations found.
"""

import os
import sys
import re
from pathlib import Path
from typing import List, Tuple, Dict
import subprocess


class ArchitectureViolation:
    """Represents an architecture violation."""
    
    def __init__(self, file_path: str, line_number: int, line_content: str, violation_type: str, description: str, critical: bool = True):
        self.file_path = file_path
        self.line_number = line_number
        self.line_content = line_content.strip()
        self.violation_type = violation_type
        self.description = description
        self.critical = critical


class CriticalArchitectureChecker:
    """Checks for CRITICAL architecture violations that block development."""
    
    def __init__(self, project_root: str):
        self.project_root = Path(project_root)
        self.router_path = self.project_root / "api_gateway" / "routers"
        self.service_path = self.project_root / "core_platform" / "services"
        self.violations: List[ArchitectureViolation] = []
    
    def check_critical(self) -> bool:
        """
        Run critical architecture checks only.
        
        Returns:
            True if no critical violations, False if critical violations found
        """
        print("🚨 CRITICAL Architecture Compliance Checks...")
        print(f"📁 Project root: {self.project_root}")
        print(f"📁 Router path: {self.router_path}")
        print()
        
        # Run only critical checks that should block development
        self.check_router_db_operations()
        self.check_repository_imports_in_routers()
        self.check_service_internal_access()
        
        # Run service checks but only warn
        self.check_public_repositories_in_services_warn()
        
        # Report results
        critical_violations = [v for v in self.violations if v.critical]
        warning_violations = [v for v in self.violations if not v.critical]
        
        if warning_violations:
            self.print_warnings(warning_violations)
        
        if critical_violations:
            self.print_critical_violations(critical_violations)
            return False
        else:
            print("✅ NO CRITICAL VIOLATIONS - Development can proceed!")
            if warning_violations:
                print("⚠️  Some service-level improvements recommended (see warnings above)")
            else:
                print("🏆 PERFECT ARCHITECTURE - A+ Grade!")
            return True
    
    def check_router_db_operations(self):
        """Check for direct database operations in routers (CRITICAL)."""
        print("🔍 Checking for direct DB operations in routers...")
        
        # Patterns that indicate direct DB operations
        db_patterns = [
            (r'await\s+session\.commit\s*\(', 'Direct session.commit() call - USE SERVICE METHODS'),
            (r'await\s+session\.execute\s*\(', 'Direct session.execute() call - USE SERVICE METHODS'),
            (r'session\.add\s*\(', 'Direct session.add() call - USE SERVICE METHODS'),
            (r'await\s+session\.flush\s*\(', 'Direct session.flush() call - USE SERVICE METHODS'),
            (r'await\s+session\.rollback\s*\(', 'Direct session.rollback() call - USE SERVICE METHODS'),
            (r'select\s*\(.*\)\.where\s*\(', 'Direct SQL select statement - USE SERVICE METHODS'),
            (r'insert\s*\(.*\)\.values\s*\(', 'Direct SQL insert statement - USE SERVICE METHODS'),
            (r'update\s*\(.*\)\.where\s*\(', 'Direct SQL update statement - USE SERVICE METHODS'),
            (r'delete\s*\(.*\)\.where\s*\(', 'Direct SQL delete statement - USE SERVICE METHODS'),
        ]
        
        self._check_patterns_in_directory(
            self.router_path,
            db_patterns,
            "CRITICAL_ROUTER_DB_VIOLATION",
            critical=True,
            exclude_files=["health.py"]  # Health checks are allowed
        )
    
    def check_repository_imports_in_routers(self):
        """Check for repository imports in routers (CRITICAL)."""
        print("🔍 Checking for repository imports in routers...")
        
        repo_import_patterns = [
            (r'from\s+core_platform\.repositories', 'Repository import in router - REMOVE IMPORT'),
            (r'from\s+.*repositories.*import', 'Repository import in router - REMOVE IMPORT'),
            (r'import.*Repository', 'Repository import in router - REMOVE IMPORT'),
        ]
        
        self._check_patterns_in_directory(
            self.router_path,
            repo_import_patterns,
            "CRITICAL_REPOSITORY_IMPORT",
            critical=True
        )
    
    def check_service_internal_access(self):
        """Check for accessing service internals from routers (CRITICAL)."""
        print("🔍 Checking for service internal access in routers...")
        
        internal_access_patterns = [
            (r'service\..*_repo\.', 'Accessing service repository property - USE SERVICE METHODS'),
            (r'service\.repo\.', 'Accessing service repo property - USE SERVICE METHODS'),
            (r'service\._[a-zA-Z_]+\.', 'Accessing service private property - USE SERVICE METHODS'),
        ]
        
        self._check_patterns_in_directory(
            self.router_path,
            internal_access_patterns,
            "CRITICAL_SERVICE_INTERNAL_ACCESS",
            critical=True
        )
    
    def check_public_repositories_in_services_warn(self):
        """Check for public repository properties in services (WARNING only)."""
        print("🔍 Checking service encapsulation (warnings only)...")
        
        # This check looks for public repo properties in service constructors
        public_repo_patterns = [
            (r'self\.[a-zA-Z_]*repo\s*=', 'Public repository property - consider making private'),
            (r'self\.repo\s*=', 'Public repo property - consider making private'),
        ]
        
        self._check_patterns_in_directory(
            self.service_path,
            public_repo_patterns,
            "SERVICE_ENCAPSULATION_WARNING",
            critical=False,  # This is just a warning
            exclude_patterns=[
                r'self\._.*repo\s*=',  # Private repos are OK
            ]
        )
    
    def _check_patterns_in_directory(
        self, 
        directory: Path, 
        patterns: List[Tuple[str, str]], 
        violation_type: str,
        critical: bool = True,
        exclude_files: List[str] = None,
        exclude_patterns: List[str] = None
    ):
        """Check for patterns in all Python files in a directory."""
        if not directory.exists():
            print(f"⚠️  Directory not found: {directory}")
            return
        
        exclude_files = exclude_files or []
        exclude_patterns = exclude_patterns or []
        
        for py_file in directory.rglob("*.py"):
            if py_file.name in exclude_files:
                continue
                
            if py_file.name.startswith("__"):
                continue
            
            try:
                with open(py_file, 'r', encoding='utf-8') as f:
                    lines = f.readlines()
                
                for line_num, line in enumerate(lines, 1):
                    # Skip comments and docstrings
                    stripped = line.strip()
                    if stripped.startswith('#') or '"""' in stripped or "'''" in stripped:
                        continue
                    
                    for pattern, description in patterns:
                        if re.search(pattern, line, re.IGNORECASE):
                            # Check if this matches any exclude patterns
                            excluded = False
                            for exclude_pattern in exclude_patterns:
                                if re.search(exclude_pattern, line, re.IGNORECASE):
                                    excluded = True
                                    break
                            
                            if not excluded:
                                violation = ArchitectureViolation(
                                    file_path=str(py_file.relative_to(self.project_root)),
                                    line_number=line_num,
                                    line_content=line,
                                    violation_type=violation_type,
                                    description=description,
                                    critical=critical
                                )
                                self.violations.append(violation)
            
            except Exception as e:
                print(f"⚠️  Error reading file {py_file}: {e}")
    
    def print_critical_violations(self, critical_violations: List[ArchitectureViolation]):
        """Print critical violations that block development."""
        print()
        print("🚨 CRITICAL ARCHITECTURE VIOLATIONS - DEVELOPMENT BLOCKED!")
        print("=" * 70)
        
        # Group violations by type
        violations_by_type: Dict[str, List[ArchitectureViolation]] = {}
        for violation in critical_violations:
            if violation.violation_type not in violations_by_type:
                violations_by_type[violation.violation_type] = []
            violations_by_type[violation.violation_type].append(violation)
        
        for violation_type, violations in violations_by_type.items():
            print(f"\n💥 {violation_type} ({len(violations)} violations):")
            print("-" * 50)
            
            for violation in violations:
                print(f"📁 {violation.file_path}:{violation.line_number}")
                print(f"🔍 {violation.description}")
                print(f"📝 Code: {violation.line_content}")
                print()
        
        print("=" * 70)
        print(f"💥 CRITICAL VIOLATIONS: {len(critical_violations)}")
        print()
        print("🚫 DEVELOPMENT SERVER STARTUP BLOCKED!")
        print("🔧 Fix these violations to continue development.")
        print()
        print("📚 Reference: CLAUDE.md section '2.1. ARCHITECTURE COMPLIANCE ACHIEVED'")
    
    def print_warnings(self, warning_violations: List[ArchitectureViolation]):
        """Print warning violations that don't block development."""
        print()
        print("⚠️  ARCHITECTURE RECOMMENDATIONS:")
        print("-" * 50)
        
        # Group warnings by type
        warnings_by_type: Dict[str, List[ArchitectureViolation]] = {}
        for violation in warning_violations:
            if violation.violation_type not in warnings_by_type:
                warnings_by_type[violation.violation_type] = []
            warnings_by_type[violation.violation_type].append(violation)
        
        for violation_type, violations in warnings_by_type.items():
            print(f"\n💡 {violation_type} ({len(violations)} items):")
            
            # Just show count for service warnings to avoid spam
            if "SERVICE" in violation_type:
                print(f"   Consider making {len(violations)} repository properties private")
                print(f"   (e.g., self._repo instead of self.repo)")
            else:
                for violation in violations[:3]:  # Show max 3 examples
                    print(f"   📁 {violation.file_path}:{violation.line_number}")
                if len(violations) > 3:
                    print(f"   ... and {len(violations) - 3} more")
        
        print()


def main():
    """Main entry point."""
    if len(sys.argv) > 1:
        project_root = sys.argv[1]
    else:
        # Default to current directory or one level up if we're in scripts/
        current_dir = Path.cwd()
        if current_dir.name == "scripts":
            project_root = current_dir.parent
        else:
            project_root = current_dir
    
    checker = CriticalArchitectureChecker(str(project_root))
    
    try:
        no_critical_violations = checker.check_critical()
        
        if no_critical_violations:
            print("\n🎉 Critical architecture compliance check PASSED!")
            print("🚀 Development server can start safely!")
            sys.exit(0)
        else:
            print("\n💥 Critical architecture compliance check FAILED!")
            print("🚫 Development server startup blocked.")
            sys.exit(1)
    
    except Exception as e:
        print(f"💥 Error running architecture checks: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()