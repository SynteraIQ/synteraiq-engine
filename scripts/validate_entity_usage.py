#!/usr/bin/env python3
"""
Validate entity field usage at compile time.

This script checks that services only access fields that actually exist on entities.
Run this as part of CI/CD or pre-commit hooks.
"""

import ast
import sys
from pathlib import Path
from typing import Dict, Set, List, Tuple
from dataclasses import dataclass

@dataclass
class EntityField:
    """Represents a field on an entity"""
    name: str
    type: str
    nullable: bool = False

# Define known entity fields based on actual database schema
ENTITY_FIELDS: Dict[str, Set[str]] = {
    'Permission': {
        # BaseEntity fields
        'id', 'created_at', 'updated_at', 'created_by', 'updated_by',
        # StandardEntityMixin fields
        'account_id', 'deleted_at',
        # Permission specific fields
        'key', 'description',
        # Relationships
        'role_permissions'
    },
    'Role': {
        # BaseEntity fields
        'id', 'created_at', 'updated_at', 'created_by', 'updated_by',
        # StandardEntityMixin fields  
        'account_id', 'deleted_at',
        # Role specific fields
        'name', 'slug', 'description', 'is_system_role',
        # Relationships
        'role_permissions', 'user_roles'
    },
    'User': {
        # BaseEntity fields
        'id', 'created_at', 'updated_at', 'created_by', 'updated_by',
        # StandardEntityMixin fields
        'account_id', 'deleted_at',
        # User specific fields
        'email', 'username', 'full_name', 'hashed_password', 'is_active',
        'is_verified', 'last_login_at', 'failed_login_attempts',
        # Relationships
        'user_roles'
    },
    'Account': {
        # BaseEntity fields
        'id', 'created_at', 'updated_at', 'created_by', 'updated_by',
        # Account specific fields
        'name', 'slug', 'is_active', 'settings'
    },
    'Workspace': {
        # BaseEntity fields
        'id', 'created_at', 'updated_at', 'created_by', 'updated_by',
        # StandardEntityMixin fields
        'account_id', 'deleted_at',
        # Workspace specific fields
        'name', 'slug', 'description', 'is_active', 'settings'
    }
}

# Fields that were incorrectly used and should be flagged
DEPRECATED_FIELDS: Dict[str, Set[str]] = {
    'Permission': {'name', 'category', 'metadata'},
    'Role': {'permissions'},  # Use role_permissions instead
}

class EntityFieldValidator(ast.NodeVisitor):
    """AST visitor to validate entity field access"""
    
    def __init__(self, filename: str):
        self.filename = filename
        self.errors: List[Tuple[int, str]] = []
        self.warnings: List[Tuple[int, str]] = []
        self.current_entity: str = None
        
    def visit_Attribute(self, node: ast.Attribute) -> None:
        """Check attribute access on entities"""
        # Try to determine if this is an entity access
        if isinstance(node.value, ast.Name):
            var_name = node.value.id
            attr_name = node.attr
            
            # Check common patterns like perm.name, role.permissions, etc.
            entity_type = self._infer_entity_type(var_name)
            if entity_type:
                self._validate_field_access(entity_type, attr_name, node.lineno)
                
        self.generic_visit(node)
        
    def _infer_entity_type(self, var_name: str) -> str:
        """Infer entity type from variable name"""
        # Common naming patterns
        patterns = {
            'perm': 'Permission',
            'permission': 'Permission',
            'role': 'Role',
            'user': 'User',
            'account': 'Account',
            'workspace': 'Workspace'
        }
        
        for pattern, entity_type in patterns.items():
            if pattern in var_name.lower():
                return entity_type
        return None
        
    def _validate_field_access(self, entity_type: str, field_name: str, lineno: int) -> None:
        """Validate that the field exists on the entity"""
        if entity_type not in ENTITY_FIELDS:
            return
            
        valid_fields = ENTITY_FIELDS[entity_type]
        deprecated_fields = DEPRECATED_FIELDS.get(entity_type, set())
        
        if field_name in deprecated_fields:
            self.errors.append((
                lineno,
                f"ERROR: Field '{field_name}' does not exist on {entity_type}. "
                f"This will cause AttributeError at runtime!"
            ))
        elif field_name not in valid_fields and not field_name.startswith('_'):
            # Ignore private attributes
            self.warnings.append((
                lineno,
                f"WARNING: Suspicious field access '{field_name}' on {entity_type}. "
                f"Valid fields: {', '.join(sorted(valid_fields))}"
            ))

def validate_file(filepath: Path) -> Tuple[List[Tuple[int, str]], List[Tuple[int, str]]]:
    """Validate a single Python file"""
    try:
        with open(filepath, 'r') as f:
            tree = ast.parse(f.read())
            
        validator = EntityFieldValidator(str(filepath))
        validator.visit(tree)
        return validator.errors, validator.warnings
        
    except SyntaxError as e:
        return [(0, f"Syntax error in file: {e}")], []
    except Exception as e:
        return [], [(0, f"Error processing file: {e}")]

def main():
    """Main validation function"""
    # Find all Python files in services directory
    services_dir = Path(__file__).parent.parent / "core_platform" / "services"
    routers_dir = Path(__file__).parent.parent / "api_gateway" / "routers"
    
    all_errors = []
    all_warnings = []
    
    for directory in [services_dir, routers_dir]:
        for py_file in directory.rglob("*.py"):
            errors, warnings = validate_file(py_file)
            
            if errors:
                print(f"\n❌ {py_file.relative_to(Path(__file__).parent.parent)}")
                for lineno, msg in errors:
                    print(f"  Line {lineno}: {msg}")
                    all_errors.append((str(py_file), lineno, msg))
                    
            if warnings and '--strict' in sys.argv:
                print(f"\n⚠️  {py_file.relative_to(Path(__file__).parent.parent)}")
                for lineno, msg in warnings:
                    print(f"  Line {lineno}: {msg}")
                    all_warnings.append((str(py_file), lineno, msg))
    
    if all_errors:
        print(f"\n\n🚨 Found {len(all_errors)} critical entity field errors!")
        print("These WILL cause AttributeError exceptions at runtime.")
        print("Fix these immediately by removing references to non-existent fields.")
        return 1
    else:
        print("\n✅ No entity field errors found!")
        
    if all_warnings and '--strict' in sys.argv:
        print(f"\n⚠️  Found {len(all_warnings)} potential issues (review these)")
        
    return 0

if __name__ == "__main__":
    sys.exit(main())