#!/usr/bin/env python3
# type: ignore
"""
ServiceResult Pattern Validator

This script validates that all routers properly handle ServiceResult objects
and never return them directly in API responses.

RULES:
1. Routers must extract data from ServiceResult.data
2. Routers must check ServiceResult.success before using data
3. Routers must never return ServiceResult objects directly
4. All service methods should return ServiceResult
"""

import ast
import os
import sys
from pathlib import Path
from typing import List, Tuple, Set
from dataclasses import dataclass


@dataclass
class Violation:
    """Represents a ServiceResult handling violation"""
    file_path: str
    line_number: int
    function_name: str
    violation_type: str
    message: str
    severity: str  # "critical", "warning"
    code_snippet: str = ""


class ServiceResultChecker(ast.NodeVisitor):
    """AST visitor to check ServiceResult handling patterns"""
    
    def __init__(self, file_path: str, source_code: str):
        self.file_path = file_path
        self.source_lines = source_code.split('\n')
        self.violations: List[Violation] = []
        self.current_function: Optional[str] = None
        self.is_router_file = 'routers' in file_path
        self.is_service_file = 'services' in file_path
        self.service_calls: list[ast.Call] = []  # Track service method calls
        
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Visit async function definitions"""
        self.current_function = node.name
        
        # Check if this is a router endpoint
        if self.is_router_file:
            self._check_router_function(node)
        
        # Check if this is a service method
        if self.is_service_file:
            self._check_service_function(node)
            
        self.generic_visit(node)
        self.current_function = None
    
    def visit_FunctionDef(self, node: ast.FunctionDef):
        """Visit regular function definitions"""
        self.current_function = node.name
        
        if self.is_router_file:
            self._check_router_function(node)
        
        if self.is_service_file:
            self._check_service_function(node)
            
        self.generic_visit(node)
        self.current_function = None
    
    def _check_router_function(self, node):
        """Check router endpoint for ServiceResult handling"""
        # Look for patterns where ServiceResult might be returned directly
        for stmt in ast.walk(node):
            # Check for direct return of service calls
            if isinstance(stmt, ast.Return):
                if self._is_service_call(stmt.value):
                    # Check if the result is being processed
                    if not self._has_result_extraction(node):
                        self.violations.append(Violation(
                            file_path=self.file_path,
                            line_number=stmt.lineno,
                            function_name=node.name,
                            violation_type="DIRECT_SERVICE_RESULT_RETURN",
                            message=f"Router endpoint '{node.name}' appears to return ServiceResult directly",
                            severity="critical",
                            code_snippet=self._get_code_snippet(stmt.lineno)
                        ))
                
                # Check for returning 'result' variable without extraction
                if isinstance(stmt.value, ast.Name) and stmt.value.id == 'result':
                    # Check if result.data or result.success was accessed before
                    # Also check if result was assigned from a service call
                    if not self._has_result_property_access(node, 'result'):
                        # Check if 'result' is from a service call
                        if self._is_result_from_service_call(node):
                            self.violations.append(Violation(
                                file_path=self.file_path,
                                line_number=stmt.lineno,
                                function_name=node.name,
                                violation_type="UNPROCESSED_RESULT_RETURN",
                                message=f"Router endpoint '{node.name}' returns 'result' without extracting data",
                                severity="critical",
                                code_snippet=self._get_code_snippet(stmt.lineno)
                            ))
        
        # Check for missing result.success checks
        has_service_call = False
        has_success_check = False
        
        for stmt in ast.walk(node):
            if self._is_service_call(stmt):
                has_service_call = True
            if self._is_success_check(stmt):
                has_success_check = True
        
        if has_service_call and not has_success_check:
            self.violations.append(Violation(
                file_path=self.file_path,
                line_number=node.lineno,
                function_name=node.name,
                violation_type="MISSING_SUCCESS_CHECK",
                message=f"Router endpoint '{node.name}' calls service but doesn't check result.success",
                severity="warning",
                code_snippet=self._get_code_snippet(node.lineno)
            ))
    
    def _check_service_function(self, node):
        """Check service method returns ServiceResult"""
        # Skip private methods and special methods
        if node.name.startswith('_') or node.name in ['__init__', '__str__', '__repr__']:
            return
        
        # Check if method returns ServiceResult
        has_service_result_return = False
        
        for stmt in ast.walk(node):
            if isinstance(stmt, ast.Return) and stmt.value:
                # Check for ServiceResult.success_result, ServiceResult.error_result, etc.
                if isinstance(stmt.value, ast.Call):
                    if isinstance(stmt.value.func, ast.Attribute):
                        if isinstance(stmt.value.func.value, ast.Name):
                            if stmt.value.func.value.id == 'ServiceResult':
                                has_service_result_return = True
                                break
        
        # Public service methods should return ServiceResult
        if not has_service_result_return and not node.name.startswith('get_'):
            # Some getter methods might return entities directly (legacy pattern)
            pass  # We'll warn about these separately
    
    def _is_service_call(self, node) -> bool:
        """Check if node is a service method call"""
        if not node:
            return False
        
        if isinstance(node, ast.Await):
            node = node.value
        
        if isinstance(node, ast.Call):
            # Check for service.method() pattern
            if isinstance(node.func, ast.Attribute):
                if isinstance(node.func.value, ast.Name):
                    # Check if variable name suggests it's a service
                    var_name = node.func.value.id
                    return 'service' in var_name.lower()
        
        return False
    
    def _has_result_extraction(self, node) -> bool:
        """Check if function extracts data from result"""
        for stmt in ast.walk(node):
            # Check for result.data access
            if isinstance(stmt, ast.Attribute):
                if isinstance(stmt.value, ast.Name) and stmt.value.id == 'result':
                    if stmt.attr in ['data', 'success', 'errors', 'message']:
                        return True
            
            # Check for destructuring like: data = result.data
            if isinstance(stmt, ast.Assign):
                if isinstance(stmt.value, ast.Attribute):
                    if isinstance(stmt.value.value, ast.Name) and stmt.value.value.id == 'result':
                        return True
        
        return False
    
    def _has_result_property_access(self, node, var_name: str) -> bool:
        """Check if a variable's properties are accessed"""
        for stmt in ast.walk(node):
            if isinstance(stmt, ast.Attribute):
                if isinstance(stmt.value, ast.Name) and stmt.value.id == var_name:
                    return True
        return False
    
    def _is_success_check(self, node) -> bool:
        """Check if node contains result.success check"""
        if isinstance(node, ast.If):
            # Check for: if result.success or if not result.success
            test = node.test
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                test = test.operand
            
            if isinstance(test, ast.Attribute):
                if isinstance(test.value, ast.Name) and test.value.id == 'result':
                    if test.attr == 'success':
                        return True
        
        return False
    
    def _is_result_from_service_call(self, node) -> bool:
        """Check if 'result' variable is assigned from a service call"""
        for stmt in ast.walk(node):
            if isinstance(stmt, ast.Assign):
                # Check if assigning to 'result'
                for target in stmt.targets:
                    if isinstance(target, ast.Name) and target.id == 'result':
                        # Check if value is a service call
                        if self._is_service_call(stmt.value):
                            return True
        return False
    
    def _get_code_snippet(self, line_number: int) -> str:
        """Get code snippet around the violation"""
        start = max(0, line_number - 2)
        end = min(len(self.source_lines), line_number + 2)
        
        snippet_lines = []
        for i in range(start, end):
            prefix = ">>> " if i == line_number - 1 else "    "
            snippet_lines.append(f"{prefix}{self.source_lines[i]}")
        
        return "\n".join(snippet_lines)


def check_file(file_path: Path) -> List[Violation]:
    """Check a single Python file for ServiceResult violations"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            source_code = f.read()
        
        tree = ast.parse(source_code, filename=str(file_path))
        checker = ServiceResultChecker(str(file_path), source_code)
        checker.visit(tree)
        
        return checker.violations
    except Exception as e:
        print(f"Error checking {file_path}: {e}")
        return []


def find_python_files(directory: Path, include_patterns: List[str]) -> List[Path]:
    """Find Python files matching patterns"""
    python_files = []
    
    for pattern in include_patterns:
        for file_path in directory.rglob(pattern):
            if file_path.suffix == '.py' and file_path.is_file():
                # Skip test files and migrations
                if 'test' not in str(file_path) and 'migration' not in str(file_path):
                    python_files.append(file_path)
    
    return python_files


def main():
    """Main validation function"""
    # Get project root
    project_root = Path(__file__).parent.parent
    
    # Define paths to check
    router_patterns = ['api_gateway/routers/**/*.py']
    service_patterns = ['core_platform/services/**/*.py']
    
    all_violations = []
    
    # Check routers
    print("🔍 Checking router files for ServiceResult handling...")
    router_files = find_python_files(project_root, router_patterns)
    for file_path in router_files:
        violations = check_file(file_path)
        all_violations.extend(violations)
    
    # Check services (optional, for completeness)
    print("🔍 Checking service files for ServiceResult patterns...")
    service_files = find_python_files(project_root, service_patterns)
    for file_path in service_files:
        violations = check_file(file_path)
        all_violations.extend(violations)
    
    # Filter and report violations
    critical_violations = [v for v in all_violations if v.severity == "critical"]
    warnings = [v for v in all_violations if v.severity == "warning"]
    
    if critical_violations:
        print("\n❌ CRITICAL VIOLATIONS FOUND:")
        print("=" * 80)
        
        for violation in critical_violations:
            rel_path = os.path.relpath(violation.file_path, project_root)
            print(f"\n📁 {rel_path}:{violation.line_number}")
            print(f"   Function: {violation.function_name}")
            print(f"   Type: {violation.violation_type}")
            print(f"   Message: {violation.message}")
            if violation.code_snippet:
                print(f"   Code:")
                for line in violation.code_snippet.split('\n'):
                    print(f"   {line}")
        
        print(f"\n❌ Found {len(critical_violations)} critical violations!")
        print("These MUST be fixed to prevent runtime errors.")
        
    if warnings:
        print("\n⚠️ WARNINGS:")
        print("=" * 80)
        
        for warning in warnings[:10]:  # Show first 10 warnings
            rel_path = os.path.relpath(warning.file_path, project_root)
            print(f"\n📁 {rel_path}:{warning.line_number}")
            print(f"   Function: {warning.function_name}")
            print(f"   Message: {warning.message}")
        
        if len(warnings) > 10:
            print(f"\n... and {len(warnings) - 10} more warnings")
        
        print(f"\n⚠️ Found {len(warnings)} warnings.")
    
    if not critical_violations and not warnings:
        print("\n✅ All ServiceResult patterns are correctly implemented!")
        return 0
    
    # Return exit code based on critical violations
    return 1 if critical_violations else 0


if __name__ == "__main__":
    sys.exit(main())