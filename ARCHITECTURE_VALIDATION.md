# Architecture Validation Guide - SynteraIQ Engine

## 1. Circular Import Detection & Prevention

### Detection Tools

#### A. Static Analysis Tool
```python
#!/usr/bin/env python3
"""
circular_import_detector.py - Detects circular imports in Python codebase
"""

import ast
import sys
from pathlib import Path
from typing import Dict, Set, List, Tuple
import networkx as nx

class ImportAnalyzer:
    def __init__(self, root_path: Path):
        self.root_path = root_path
        self.import_graph = nx.DiGraph()
        self.module_imports: Dict[str, Set[str]] = {}
        
    def analyze_file(self, file_path: Path) -> Set[str]:
        """Extract all imports from a Python file."""
        imports = set()
        try:
            with open(file_path, 'r') as f:
                tree = ast.parse(f.read())
                
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.add(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        imports.add(node.module)
                        
        except Exception as e:
            print(f"Error analyzing {file_path}: {e}")
            
        return imports
    
    def build_import_graph(self):
        """Build a directed graph of all imports."""
        for py_file in self.root_path.rglob("*.py"):
            if "venv" in str(py_file) or "__pycache__" in str(py_file):
                continue
                
            module_name = self.path_to_module(py_file)
            imports = self.analyze_file(py_file)
            
            self.module_imports[module_name] = imports
            
            for imported in imports:
                if imported.startswith(("core_platform", "api_gateway", "flow")):
                    self.import_graph.add_edge(module_name, imported)
    
    def find_circular_imports(self) -> List[List[str]]:
        """Find all circular import cycles."""
        try:
            cycles = list(nx.simple_cycles(self.import_graph))
            return cycles
        except:
            return []
    
    def path_to_module(self, file_path: Path) -> str:
        """Convert file path to module name."""
        relative = file_path.relative_to(self.root_path)
        module = str(relative.with_suffix("")).replace("/", ".")
        return module

def detect_circular_imports():
    analyzer = ImportAnalyzer(Path("."))
    analyzer.build_import_graph()
    cycles = analyzer.find_circular_imports()
    
    if cycles:
        print("🔴 Circular imports detected:")
        for cycle in cycles:
            print(f"  Cycle: {' -> '.join(cycle)} -> {cycle[0]}")
    else:
        print("✅ No circular imports detected")
    
    return len(cycles) == 0

if __name__ == "__main__":
    sys.exit(0 if detect_circular_imports() else 1)
```

#### B. Runtime Detection
```python
# Add to your __init__.py or startup code
import sys
import warnings

class CircularImportDetector:
    _import_stack = []
    
    @classmethod
    def track_import(cls, module_name: str):
        if module_name in cls._import_stack:
            cycle = cls._import_stack[cls._import_stack.index(module_name):] + [module_name]
            warnings.warn(f"Circular import detected: {' -> '.join(cycle)}")
        cls._import_stack.append(module_name)
        
    @classmethod
    def complete_import(cls, module_name: str):
        if module_name in cls._import_stack:
            cls._import_stack.remove(module_name)

# Use in module __init__.py:
# CircularImportDetector.track_import(__name__)
# # ... module code ...
# CircularImportDetector.complete_import(__name__)
```

### Prevention Patterns

#### ✅ GOOD: Dependency Injection
```python
# Instead of importing at module level
class UserService:
    def __init__(self, account_service=None):
        # Inject dependency instead of importing
        self.account_service = account_service or self._get_account_service()
    
    def _get_account_service(self):
        # Import only when needed
        from .account_service import AccountService
        return AccountService()
```

#### ✅ GOOD: Interface/Protocol Pattern
```python
# Define protocols/interfaces
from typing import Protocol

class IAccountService(Protocol):
    async def get_account(self, id: UUID) -> Account: ...

class UserService:
    def __init__(self, account_service: IAccountService):
        self.account_service = account_service
```

#### ✅ GOOD: Late Import Pattern
```python
# Only for TYPE_CHECKING
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .account_service import AccountService

class UserService:
    def get_account_service(self) -> "AccountService":
        # Import at runtime only when needed
        from .account_service import AccountService
        return AccountService()
```

#### ❌ BAD: Circular Module Dependencies
```python
# account_service.py
from .user_service import UserService  # User imports Account

# user_service.py  
from .account_service import AccountService  # Account imports User
```

## 2. Entity-Mapper Field Validation

### Automated Field Consistency Checker
```python
#!/usr/bin/env python3
"""
entity_mapper_validator.py - Validates entity and mapper field consistency
"""

import ast
import inspect
from pathlib import Path
from typing import Dict, Set, List, Any
from sqlalchemy import inspect as sqla_inspect

class EntityMapperValidator:
    def __init__(self):
        self.entities: Dict[str, Set[str]] = {}
        self.mappers: Dict[str, Set[str]] = {}
        self.contracts: Dict[str, Set[str]] = {}
        
    def extract_entity_fields(self, entity_class) -> Set[str]:
        """Extract all fields from SQLAlchemy entity."""
        try:
            mapper = sqla_inspect(entity_class)
            fields = set()
            
            # Get column names
            for column in mapper.columns:
                fields.add(column.key)
                
            # Get relationships
            for rel in mapper.relationships:
                fields.add(rel.key)
                
            # Get hybrid properties
            for prop_name in dir(entity_class):
                prop = getattr(entity_class, prop_name)
                if hasattr(prop, 'hybrid_property'):
                    fields.add(prop_name)
                    
            return fields
        except:
            return set()
    
    def extract_pydantic_fields(self, model_class) -> Set[str]:
        """Extract fields from Pydantic model."""
        try:
            return set(model_class.__fields__.keys())
        except:
            return set()
    
    def extract_mapper_fields(self, mapper_file: Path) -> Dict[str, Set[str]]:
        """Extract fields being mapped in mapper functions."""
        mapped_fields = {}
        
        with open(mapper_file, 'r') as f:
            tree = ast.parse(f.read())
            
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                if node.name.startswith(('to_', 'from_')):
                    fields = set()
                    
                    # Find field accesses
                    for subnode in ast.walk(node):
                        if isinstance(subnode, ast.Attribute):
                            fields.add(subnode.attr)
                        elif isinstance(subnode, ast.Subscript):
                            if isinstance(subnode.slice, ast.Constant):
                                fields.add(subnode.slice.value)
                                
                    mapped_fields[node.name] = fields
                    
        return mapped_fields
    
    def validate_consistency(self) -> List[str]:
        """Check for field mismatches."""
        issues = []
        
        # Compare entities with their mappers
        for entity_name, entity_fields in self.entities.items():
            mapper_name = f"{entity_name}Mapper"
            if mapper_name in self.mappers:
                mapper_fields = self.mappers[mapper_name]
                
                # Fields in entity but not in mapper
                unmapped = entity_fields - mapper_fields
                if unmapped:
                    issues.append(
                        f"Entity {entity_name} has unmapped fields: {unmapped}"
                    )
                
                # Fields in mapper but not in entity
                extra = mapper_fields - entity_fields
                if extra:
                    issues.append(
                        f"Mapper {mapper_name} maps non-existent fields: {extra}"
                    )
        
        return issues

def validate_entity_mapper_consistency():
    """Run validation and report issues."""
    validator = EntityMapperValidator()
    
    # Load entities
    from core_platform.entities.finance.capex import CapExProposal
    validator.entities['CapExProposal'] = validator.extract_entity_fields(CapExProposal)
    
    # Load contracts
    from api_gateway.contracts.v1.finance.capex import ProposalResponse
    validator.contracts['ProposalResponse'] = validator.extract_pydantic_fields(ProposalResponse)
    
    # Analyze mappers
    mapper_files = Path("api_gateway/mappers").rglob("*.py")
    for mapper_file in mapper_files:
        fields = validator.extract_mapper_fields(mapper_file)
        validator.mappers.update(fields)
    
    issues = validator.validate_consistency()
    
    if issues:
        print("❌ Entity-Mapper inconsistencies found:")
        for issue in issues:
            print(f"  - {issue}")
        return False
    else:
        print("✅ Entity-Mapper fields are consistent")
        return True
```

### Contract-Entity-Mapper Validation Pattern
```python
from typing import Set, Dict, Any
from dataclasses import dataclass

@dataclass
class FieldMapping:
    """Track field mappings across layers."""
    entity_field: str
    contract_field: str
    mapper_method: str
    transform: str = "direct"  # direct, computed, renamed, ignored

class MappingValidator:
    """Validate field mappings across all layers."""
    
    def __init__(self):
        self.mappings: List[FieldMapping] = []
        
    def validate_response_completeness(
        self,
        entity: Any,
        contract: Any,
        mapper_result: Dict
    ) -> List[str]:
        """Check if all required contract fields are populated."""
        issues = []
        
        # Get contract required fields
        required_fields = {
            field_name for field_name, field_info 
            in contract.__fields__.items() 
            if field_info.required
        }
        
        # Check mapper result has all required fields
        missing_fields = required_fields - set(mapper_result.keys())
        if missing_fields:
            issues.append(f"Missing required fields: {missing_fields}")
            
        # Check for None values in non-optional fields
        for field_name, field_info in contract.__fields__.items():
            if not field_info.allow_none and mapper_result.get(field_name) is None:
                issues.append(f"Non-optional field {field_name} is None")
                
        return issues
```

## 3. Best Practices for Architecture Validation

### A. Layer Dependency Rules
```python
# dependency_validator.py

LAYER_HIERARCHY = {
    "api_gateway.routers": ["api_gateway.contracts", "api_gateway.mappers", "core_platform.services"],
    "api_gateway.mappers": ["api_gateway.contracts", "core_platform.entities"],
    "api_gateway.contracts": [],  # No dependencies on other layers
    "core_platform.services": ["core_platform.repositories", "core_platform.entities"],
    "core_platform.repositories": ["core_platform.entities"],
    "core_platform.entities": [],  # Base layer
}

def validate_layer_dependencies(module_path: str, imports: Set[str]) -> List[str]:
    """Check if module follows layer dependency rules."""
    violations = []
    
    # Determine module's layer
    module_layer = None
    for layer in LAYER_HIERARCHY:
        if module_path.startswith(layer):
            module_layer = layer
            break
    
    if not module_layer:
        return []
    
    allowed_deps = LAYER_HIERARCHY[module_layer]
    
    for imported in imports:
        # Check if import violates layer rules
        import_allowed = False
        for allowed in allowed_deps:
            if imported.startswith(allowed):
                import_allowed = True
                break
        
        if not import_allowed and imported.startswith(("api_gateway", "core_platform")):
            violations.append(
                f"{module_path} illegally imports {imported} "
                f"(allowed: {allowed_deps})"
            )
    
    return violations
```

### B. Automated Testing for Architecture
```python
# tests/test_architecture.py

import pytest
from pathlib import Path

class TestArchitectureIntegrity:
    
    def test_no_circular_imports(self):
        """Ensure no circular dependencies exist."""
        from scripts.circular_import_detector import detect_circular_imports
        assert detect_circular_imports(), "Circular imports detected"
    
    def test_entity_mapper_consistency(self):
        """Ensure all entity fields are properly mapped."""
        from scripts.entity_mapper_validator import validate_entity_mapper_consistency
        assert validate_entity_mapper_consistency()
    
    def test_layer_dependencies(self):
        """Ensure layers follow dependency rules."""
        violations = []
        
        for py_file in Path(".").rglob("*.py"):
            if "venv" in str(py_file):
                continue
                
            module = str(py_file).replace("/", ".")
            imports = extract_imports(py_file)
            violations.extend(validate_layer_dependencies(module, imports))
        
        assert not violations, f"Layer violations: {violations}"
    
    def test_service_returns_service_result(self):
        """Ensure all service methods return ServiceResult."""
        from core_platform.services import BaseService
        
        for service_file in Path("core_platform/services").rglob("*.py"):
            module = import_module(service_file)
            
            for name, obj in inspect.getmembers(module):
                if inspect.isclass(obj) and issubclass(obj, BaseService):
                    for method_name, method in inspect.getmembers(obj):
                        if method_name.startswith("_"):
                            continue
                        if inspect.iscoroutinefunction(method):
                            # Check return type annotation
                            hints = get_type_hints(method)
                            return_type = hints.get('return')
                            
                            assert 'ServiceResult' in str(return_type), \
                                f"{obj.__name__}.{method_name} should return ServiceResult"
```

### C. Pre-commit Hooks
```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: check-circular-imports
        name: Check for circular imports
        entry: python scripts/circular_import_detector.py
        language: system
        files: \.py$
        
      - id: validate-entity-mappers
        name: Validate entity-mapper consistency
        entry: python scripts/entity_mapper_validator.py
        language: system
        files: ^(core_platform/entities|api_gateway/mappers)/.*\.py$
        
      - id: check-layer-dependencies
        name: Check architecture layer dependencies
        entry: python scripts/layer_dependency_validator.py
        language: system
        files: \.py$
```

### D. CI/CD Integration
```yaml
# .github/workflows/architecture-validation.yml
name: Architecture Validation

on: [push, pull_request]

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.11'
          
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install networkx
          
      - name: Check circular imports
        run: python scripts/circular_import_detector.py
        
      - name: Validate entity-mapper consistency
        run: python scripts/entity_mapper_validator.py
        
      - name: Check layer dependencies
        run: python scripts/layer_dependency_validator.py
        
      - name: Run architecture tests
        run: pytest tests/test_architecture.py -v
```

## 4. Common Architecture Issues & Solutions

### Issue 1: Entity-Mapper Drift
**Problem**: Entity changes but mapper not updated
**Solution**: 
```python
class CapExProposalMapper:
    @staticmethod
    def validate_mapping(entity: CapExProposal, response: ProposalResponse):
        """Validate all entity fields are mapped."""
        entity_fields = set(vars(entity).keys())
        response_fields = set(response.dict().keys())
        
        # Log unmapped fields
        unmapped = entity_fields - response_fields
        if unmapped:
            logger.warning(f"Unmapped fields: {unmapped}")
```

### Issue 2: Circular Service Dependencies
**Problem**: ServiceA needs ServiceB, ServiceB needs ServiceA
**Solution**: Extract shared logic to a third service
```python
# ❌ BAD
class UserService:
    def __init__(self, account_service: AccountService):
        self.account_service = account_service

class AccountService:
    def __init__(self, user_service: UserService):
        self.user_service = user_service

# ✅ GOOD
class SharedService:
    """Shared business logic"""
    pass

class UserService:
    def __init__(self, shared_service: SharedService):
        self.shared_service = shared_service

class AccountService:
    def __init__(self, shared_service: SharedService):
        self.shared_service = shared_service
```

### Issue 3: Missing Contract Fields
**Problem**: API returns incomplete data
**Solution**: Comprehensive mapper testing
```python
def test_proposal_mapper_completeness():
    entity = CapExProposal(...)  # Full entity
    response = CapExProposalMapper.to_response(entity)
    
    # Check all required fields are present
    assert response.id is not None
    assert response.title is not None
    assert response.status is not None
    # ... check all fields
```

## 5. Monitoring & Alerting

### Runtime Validation
```python
from functools import wraps

def validate_mapper_output(contract_class):
    """Decorator to validate mapper output at runtime."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            result = func(*args, **kwargs)
            
            # Validate against contract
            try:
                validated = contract_class(**result)
            except ValidationError as e:
                logger.error(f"Mapper validation failed: {e}")
                raise
                
            return result
        return wrapper
    return decorator

class CapExProposalMapper:
    @validate_mapper_output(ProposalResponse)
    def to_response(entity: CapExProposal) -> dict:
        # Mapping logic
        pass
```

## 6. Task Integration

Add these to your Taskfile.yml:
```yaml
validate:architecture:
  desc: "Run all architecture validations"
  cmds:
    - python scripts/circular_import_detector.py
    - python scripts/entity_mapper_validator.py
    - python scripts/layer_dependency_validator.py
    
validate:circular:
  desc: "Check for circular imports"
  cmds:
    - python scripts/circular_import_detector.py
    
validate:mappers:
  desc: "Validate entity-mapper consistency"
  cmds:
    - python scripts/entity_mapper_validator.py
```

## Summary

1. **Circular Imports**: Use static analysis tools and dependency injection
2. **Entity-Mapper Consistency**: Automated validation scripts and tests
3. **Layer Dependencies**: Enforce architectural boundaries
4. **Pre-commit Hooks**: Catch issues before commit
5. **CI/CD Integration**: Validate on every push
6. **Runtime Validation**: Catch issues in production

Run `task validate:architecture` regularly to ensure architectural integrity.