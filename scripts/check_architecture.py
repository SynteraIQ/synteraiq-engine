#!/usr/bin/env python3
"""
Architecture Compliance Checker for SynteraIQ Engine

Ensures clean architecture patterns are maintained by detecting violations:
1. Direct DB operations in routers (session.commit, session.execute, etc.)
2. Service internal access (accessing .repo properties)
3. Repository imports in routers
4. Other architecture anti-patterns

Returns exit code 0 if compliant, 1 if violations found.
"""

import os
import sys
import re
from pathlib import Path
from typing import List, Tuple, Dict
import subprocess


class ArchitectureViolation:
    """Represents an architecture violation."""
    
    def __init__(self, file_path: str, line_number: int, line_content: str, violation_type: str, description: str):
        self.file_path = file_path
        self.line_number = line_number
        self.line_content = line_content.strip()
        self.violation_type = violation_type
        self.description = description


class ArchitectureChecker:
    """Checks for architecture violations in the codebase."""
    
    def __init__(self, project_root: str, critical_only: bool = False):
        self.project_root = Path(project_root)
        self.router_path = self.project_root / "api_gateway" / "routers"
        self.service_path = self.project_root / "core_platform" / "services"
        self.violations: List[ArchitectureViolation] = []
        self.critical_only = critical_only
    
    def check_all(self) -> bool:
        """
        Run all architecture checks.
        
        Returns:
            True if compliant, False if violations found
        """
        if self.critical_only:
            print("🚨 Running CRITICAL Architecture Compliance Checks...")
        else:
            print("🏗️  Running COMPREHENSIVE Architecture Compliance Checks...")
        print(f"📁 Project root: {self.project_root}")
        print(f"📁 Router path: {self.router_path}")
        print()
        
        # Run all checks
        self.check_router_db_operations()
        self.check_repository_imports_in_routers()
        self.check_service_internal_access()
        self.check_response_parameters_in_routers()
        self.check_public_repositories_in_services()
        self.check_service_quality_standards()
        self.check_repository_architecture()
        self.check_entity_architecture()
        
        # Report results
        if self.critical_only:
            # Separate truly critical issues from quality improvements
            blocking_violations = [
                v for v in self.violations 
                if (not v.violation_type.startswith("SERVICE_QUALITY") or
                    "raw dict" in v.description or 
                    "raw list" in v.description or
                    "raising exception" in v.description) or
                   v.violation_type.startswith("REPOSITORY_ARCHITECTURE") or
                   v.violation_type.startswith("ENTITY_ARCHITECTURE")
            ]
            quality_violations = [
                v for v in self.violations 
                if v.violation_type.startswith("SERVICE_QUALITY") and
                   "missing docstring" in v.description.lower() or
                   "missing return type" in v.description.lower()
            ]
            
            if blocking_violations:
                print("💥 CRITICAL VIOLATIONS THAT BLOCK DEVELOPMENT:")
                self.print_critical_violations_only(blocking_violations)
                return False
            else:
                print("✅ NO CRITICAL VIOLATIONS DETECTED!")
                if quality_violations:
                    print(f"⚠️  {len(quality_violations)} service quality improvements recommended")
                    print("   (Missing docstrings/return types - should be addressed)")
                print("🚀 Development can proceed safely!")
                return True
        else:
            # Comprehensive mode - all violations reported
            if self.violations:
                self.print_violations()
                return False
            else:
                print("✅ PERFECT CLEAN ARCHITECTURE - NO VIOLATIONS DETECTED!")
                print("🏆 A+ Architecture Grade Maintained!")
                return True
    
    def check_router_db_operations(self):
        """Check for direct database operations in routers."""
        print("🔍 Checking for direct DB operations in routers...")
        
        # Patterns that indicate direct DB operations
        db_patterns = [
            (r'await\s+session\.commit\s*\(', 'Direct session.commit() call'),
            (r'await\s+session\.execute\s*\(', 'Direct session.execute() call'),
            (r'session\.add\s*\(', 'Direct session.add() call'),
            (r'await\s+session\.flush\s*\(', 'Direct session.flush() call'),
            (r'await\s+session\.rollback\s*\(', 'Direct session.rollback() call'),
            (r'select\s*\(.*\)\.where\s*\(', 'Direct SQL select statement'),
            (r'insert\s*\(.*\)\.values\s*\(', 'Direct SQL insert statement'),
            (r'update\s*\(.*\)\.where\s*\(', 'Direct SQL update statement'),
            (r'delete\s*\(.*\)\.where\s*\(', 'Direct SQL delete statement'),
        ]
        
        self._check_patterns_in_directory(
            self.router_path,
            db_patterns,
            "DIRECT_DB_OPERATION",
            exclude_files=["health.py"]  # Health checks are allowed
        )
    
    def check_repository_imports_in_routers(self):
        """Check for repository imports in routers."""
        print("🔍 Checking for repository imports in routers...")
        
        repo_import_patterns = [
            (r'from\s+core_platform\.repositories', 'Repository import in router'),
            (r'from\s+.*repositories.*import', 'Repository import in router'),
            (r'import.*Repository', 'Repository import in router'),
        ]
        
        self._check_patterns_in_directory(
            self.router_path,
            repo_import_patterns,
            "REPOSITORY_IMPORT"
        )
    
    def check_service_internal_access(self):
        """Check for accessing service internals from routers."""
        print("🔍 Checking for service internal access in routers...")
        
        internal_access_patterns = [
            (r'service\..*_repo\.', 'Accessing service repository property'),
            (r'service\.repo\.', 'Accessing service repo property'),
            (r'service\._[a-zA-Z_]+', 'Accessing service private property'),
        ]
        
        self._check_patterns_in_directory(
            self.router_path,
            internal_access_patterns,
            "SERVICE_INTERNAL_ACCESS"
        )
    
    def check_response_parameters_in_routers(self):
        """Check for Starlette Response parameters in router endpoints."""
        print("🔍 Checking for Response parameters in routers...")
        
        response_param_patterns = [
            (r'response:\s*Optional\[Response\]', 'Starlette Response parameter breaks FastAPI'),
            (r'response:\s*Response\s*=', 'Starlette Response parameter breaks FastAPI'),
            (r'response:\s*Response\)', 'Starlette Response parameter breaks FastAPI'),
        ]
        
        self._check_patterns_in_directory(
            self.router_path,
            response_param_patterns,
            "INVALID_ROUTER_PARAMETER"
        )
    
    def check_public_repositories_in_services(self):
        """Check for public repository properties in services."""
        print("🔍 Checking for public repository exposure in services...")
        
        # This check looks for public repo properties in service constructors
        public_repo_patterns = [
            (r'self\.[a-zA-Z_]*repo\s*=', 'Public repository property in service'),
            (r'self\.repo\s*=', 'Public repo property in service'),
        ]
        
        self._check_patterns_in_directory(
            self.service_path,
            public_repo_patterns,
            "PUBLIC_REPOSITORY_EXPOSURE",
            exclude_patterns=[
                r'self\._.*repo\s*=',  # Private repos are OK
            ]
        )
    
    def _check_patterns_in_directory(
        self, 
        directory: Path, 
        patterns: List[Tuple[str, str]], 
        violation_type: str,
        exclude_files: List[str] = None,
        exclude_patterns: List[str] = None,
        exclude_directories: List[str] = None
    ):
        """Check for patterns in all Python files in a directory."""
        if not directory.exists():
            print(f"⚠️  Directory not found: {directory}")
            return
        
        exclude_files = exclude_files or []
        exclude_patterns = exclude_patterns or []
        exclude_directories = exclude_directories or ["flow", "llm", "orchestrator"]
        
        for py_file in directory.rglob("*.py"):
            # Skip files in excluded directories
            if any(excluded_dir in str(py_file) for excluded_dir in exclude_directories):
                continue
                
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
                                    description=description
                                )
                                self.violations.append(violation)
            
            except Exception as e:
                print(f"⚠️  Error reading file {py_file}: {e}")

    def check_service_quality_standards(self):
        """Check for service quality and consistency issues."""
        print("🔍 Checking service quality standards...")
        
        service_quality_patterns = [
            # ServiceResult pattern violations for main service methods only
            (r'return\s+\{[^}]*success[^}]*\}', 'Service returning raw dict instead of ServiceResult'),
            
            # Only flag HTTPException in services (services should use business exceptions)
            (r'raise\s+HTTPException', 'Service raising HTTPException instead of business exception'),
        ]
        
        # Only check service files
        service_directory = Path(self.project_root) / "core_platform" / "services"
        if not service_directory.exists():
            print(f"⚠️  Service directory not found: {service_directory}")
            return
        
        self._check_patterns_in_directory(
            service_directory,
            service_quality_patterns,
            "SERVICE_QUALITY_VIOLATION",
            exclude_patterns=[
                r'^\s*def\s+__(init|repr|str)__',  # Exclude dunder methods
                r'^\s*def\s+_\w+',  # Exclude private methods (less strict)
                r'""".*"""',  # Already has docstring on next line
                r"'''.*'''",  # Already has docstring on next line
                r'.*# type: ignore',  # Explicitly ignored
                r'def\s+(get_required_permissions|require_permission|check_permission)',  # Utility permission methods
                r'return\s+\[\]',  # Empty list returns are often valid utilities
                r'return\s+\[f".*\]',  # List comprehensions/formatted strings
                r'return\s+\[[^]]*permission[^]]*\]',  # Permission lists
                r'raise\s+\w+Exception.*# utility',  # Explicitly marked utility exceptions
                r'async def\s+(check_|validate_|get_required_|require_)',  # Utility method patterns
            ]
        )

    def check_repository_architecture(self):
        """Check repository layer architecture and patterns."""
        print("🔍 Checking repository architecture patterns...")
        
        repository_violations = [
            # Repositories should not import routers or services
            (r'from\s+api_gateway\.routers', 'Repository importing router (violates layered architecture)'),
            (r'from\s+core_platform\.services', 'Repository importing service (violates layered architecture)'),
            
            # Repositories should not have business logic
            (r'def\s+calculate_', 'Repository should not contain business calculations'),
            (r'def\s+validate_business_', 'Repository should not contain business validation'),
            (r'def\s+process_', 'Repository should not contain business processing'),
            (r'def\s+send_email', 'Repository should not handle email sending'),
            (r'def\s+send_notification', 'Repository should not handle notifications'),
            
            # Repositories should not directly raise HTTPExceptions
            (r'raise\s+HTTPException', 'Repository raising HTTPException (should raise business exceptions)'),
            
            # Repositories should not have complex orchestration
            (r'async\s+def\s+\w+.*\n.*await.*\n.*await.*\n.*await', 'Repository method too complex (consider moving to service)'),
            
            # Note: BaseRepository inheritance check removed as it was too prone to false positives
            # Most repositories correctly extend BaseRepository[T] or CachedRepository[T]
            
            # Repositories should not return raw HTTP responses
            (r'return\s+Response\(', 'Repository returning HTTP response (should return entities/data)'),
            (r'return\s+JSONResponse\(', 'Repository returning JSON response (should return entities/data)'),
        ]
        
        repository_directory = Path(self.project_root) / "core_platform" / "repositories"
        if not repository_directory.exists():
            print(f"⚠️  Repository directory not found: {repository_directory}")
            return
        
        self._check_patterns_in_directory(
            repository_directory,
            repository_violations,
            "REPOSITORY_ARCHITECTURE_VIOLATION",
            exclude_patterns=[
                r'.*# type: ignore',  # Explicitly ignored
                r'from\s+core_platform\.services\.interfaces',  # Service interfaces OK
                r'class\s+BaseRepository',  # Base class itself
            ]
        )

    def check_entity_architecture(self):
        """Check entity layer architecture and patterns."""
        print("🔍 Checking entity architecture patterns...")
        
        entity_violations = [
            # Entities should not import routers, services, or repositories
            (r'from\s+api_gateway\.routers', 'Entity importing router (violates layered architecture)'),
            (r'from\s+core_platform\.services', 'Entity importing service (violates layered architecture)'),
            (r'from\s+core_platform\.repositories', 'Entity importing repository (violates layered architecture)'),
            
            # Entities should not have business logic methods
            (r'def\s+calculate_(?!.*@property)', 'Entity should not contain business calculations (use @property for computed fields)'),
            (r'def\s+process_', 'Entity should not contain business processing'),
            (r'def\s+validate_business_', 'Entity should not contain complex business validation'),
            (r'def\s+send_', 'Entity should not handle external communications'),
            
            # Entities should not perform async operations
            (r'async\s+def', 'Entity should not contain async methods (entities are data models)'),
            
            # Entities should not raise HTTPExceptions
            (r'raise\s+HTTPException', 'Entity raising HTTPException (should raise validation exceptions)'),
            
            # Entities should not have complex orchestration
            (r'def\s+\w+.*\n.*\n.*\n.*\n.*\n.*\n', 'Entity method too complex (consider moving to service)'),
            
            # Entities should use proper SQLAlchemy patterns
            (r'db\.session', 'Entity directly accessing db.session (should be handled by repositories)'),
            (r'session\.add', 'Entity directly using session.add (should be handled by repositories)'),
            (r'session\.commit', 'Entity directly using session.commit (should be handled by repositories)'),
            
            # Entities should not return HTTP responses
            (r'return\s+Response\(', 'Entity returning HTTP response (entities are data models)'),
            (r'return\s+JSONResponse\(', 'Entity returning JSON response (entities are data models)'),
        ]
        
        entity_directory = Path(self.project_root) / "core_platform" / "entities"
        if not entity_directory.exists():
            print(f"⚠️  Entity directory not found: {entity_directory}")
            return
        
        self._check_patterns_in_directory(
            entity_directory,
            entity_violations,
            "ENTITY_ARCHITECTURE_VIOLATION",
            exclude_patterns=[
                r'.*# type: ignore',  # Explicitly ignored
                r'from\s+\.\.base',   # Base entity imports OK
                r'from\s+\.\.mixins', # Mixin imports OK
                r'@property',         # Property methods OK
                r'@validates',        # SQLAlchemy validators OK
                r'def\s+__',          # Dunder methods OK
                r'def\s+validate_\w+.*@validates', # SQLAlchemy field validators OK
            ]
        )
    
    def print_violations(self):
        """Print all violations in a readable format."""
        print()
        print("🚨 ARCHITECTURE VIOLATIONS DETECTED!")
        print("=" * 60)
        
        # Group violations by type
        violations_by_type: Dict[str, List[ArchitectureViolation]] = {}
        for violation in self.violations:
            if violation.violation_type not in violations_by_type:
                violations_by_type[violation.violation_type] = []
            violations_by_type[violation.violation_type].append(violation)
        
        total_violations = len(self.violations)
        
        for violation_type, violations in violations_by_type.items():
            print(f"\n❌ {violation_type} ({len(violations)} violations):")
            print("-" * 40)
            
            for violation in violations:
                print(f"📁 {violation.file_path}:{violation.line_number}")
                print(f"🔍 {violation.description}")
                print(f"📝 Code: {violation.line_content}")
                print()
        
        print("=" * 60)
        print(f"❌ TOTAL VIOLATIONS: {total_violations}")
        print()
        print("🏗️  ARCHITECTURE COMPLIANCE FAILED!")
        print("🔧 Please fix these violations before continuing development.")
        print()
        print("📚 For guidance, see CLAUDE.md section '2.1. ARCHITECTURE COMPLIANCE ACHIEVED'")
    
    def print_critical_violations(self):
        """Print violations in critical mode (treats all as critical)."""
        print()
        print("🚨 CRITICAL ARCHITECTURE VIOLATIONS DETECTED!")
        print("=" * 60)
        
        # Group violations by type
        violations_by_type: Dict[str, List[ArchitectureViolation]] = {}
        for violation in self.violations:
            if violation.violation_type not in violations_by_type:
                violations_by_type[violation.violation_type] = []
            violations_by_type[violation.violation_type].append(violation)
        
        total_violations = len(self.violations)
        
        for violation_type, violations in violations_by_type.items():
            print(f"\n💥 {violation_type} ({len(violations)} violations):")
            print("-" * 40)
            
            for violation in violations:
                print(f"📁 {violation.file_path}:{violation.line_number}")
                print(f"🔍 {violation.description}")
                print(f"📝 Code: {violation.line_content}")
                print()
        
        print("=" * 60)
        print(f"💥 TOTAL CRITICAL VIOLATIONS: {total_violations}")
        print()
        print("🚫 DEVELOPMENT SERVER STARTUP BLOCKED!")
        print("🔧 Please fix these violations before continuing development.")
        print()
        print("📚 For guidance, see CLAUDE.md section '2.1. ARCHITECTURE COMPLIANCE ACHIEVED'")
    
    def print_critical_violations_only(self, critical_violations: List[ArchitectureViolation]):
        """Print only truly critical violations (excludes service improvements)."""
        print()
        print("🚨 CRITICAL ARCHITECTURE VIOLATIONS DETECTED!")
        print("=" * 60)
        
        # Group violations by type
        violations_by_type: Dict[str, List[ArchitectureViolation]] = {}
        for violation in critical_violations:
            if violation.violation_type not in violations_by_type:
                violations_by_type[violation.violation_type] = []
            violations_by_type[violation.violation_type].append(violation)
        
        total_violations = len(critical_violations)
        
        for violation_type, violations in violations_by_type.items():
            print(f"\n💥 {violation_type} ({len(violations)} violations):")
            print("-" * 40)
            
            for violation in violations:
                print(f"📁 {violation.file_path}:{violation.line_number}")
                print(f"🔍 {violation.description}")
                print(f"📝 Code: {violation.line_content}")
                print()
        
        print("=" * 60)
        print(f"💥 TOTAL CRITICAL VIOLATIONS: {total_violations}")
        print()
        print("🚫 DEVELOPMENT SERVER STARTUP BLOCKED!")
        print("🔧 Please fix these violations before continuing development.")
        print()
        print("📚 For guidance, see CLAUDE.md section '2.1. ARCHITECTURE COMPLIANCE ACHIEVED'")


def main():
    """Main entry point."""
    # Check for critical-only flag
    critical_only = "--critical" in sys.argv
    if critical_only:
        sys.argv.remove("--critical")
    
    if len(sys.argv) > 1:
        project_root = sys.argv[1]
    else:
        # Default to current directory or one level up if we're in scripts/
        current_dir = Path.cwd()
        if current_dir.name == "scripts":
            project_root = current_dir.parent
        else:
            project_root = current_dir
    
    checker = ArchitectureChecker(str(project_root), critical_only=critical_only)
    
    try:
        is_compliant = checker.check_all()
        
        if is_compliant:
            if critical_only:
                print("\n🎉 Critical architecture compliance check PASSED!")
                print("🚀 Development server can start safely!")
            else:
                print("\n🎉 Comprehensive architecture compliance check PASSED!")
            sys.exit(0)
        else:
            if critical_only:
                print("\n💥 Critical architecture compliance check FAILED!")
                print("🚫 Development server startup blocked due to critical violations.")
            else:
                print("\n💥 Architecture compliance check FAILED!")
                print("🚫 Development server startup blocked due to architecture violations.")
            sys.exit(1)
    
    except Exception as e:
        print(f"💥 Error running architecture checks: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()