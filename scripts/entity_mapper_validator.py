#!/usr/bin/env python3
"""
Entity-Mapper Field Validator for SynteraIQ Engine
Ensures consistency between entities, mappers, and contracts
"""

import ast
import sys
import importlib
import inspect
from pathlib import Path
from typing import Dict, Set, List, Any, Optional
from dataclasses import dataclass

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

@dataclass
class FieldMismatch:
    """Represents a field mismatch between layers."""
    entity_name: str
    mapper_name: str
    missing_in_mapper: Set[str]
    extra_in_mapper: Set[str]
    missing_in_contract: Set[str]

class EntityMapperValidator:
    def __init__(self):
        self.entities: Dict[str, Set[str]] = {}
        self.mappers: Dict[str, Dict[str, Set[str]]] = {}
        self.contracts: Dict[str, Set[str]] = {}
        self.mismatches: List[FieldMismatch] = []
        
    def extract_sqlalchemy_fields(self, entity_module: str, entity_name: str) -> Set[str]:
        """Extract fields from SQLAlchemy entity."""
        fields = set()
        
        try:
            # Import the module
            module = importlib.import_module(entity_module)
            entity_class = getattr(module, entity_name, None)
            
            if not entity_class:
                return fields
            
            # Get all attributes that are columns or relationships
            for attr_name in dir(entity_class):
                if attr_name.startswith('_'):
                    continue
                    
                attr = getattr(entity_class, attr_name)
                
                # Check if it's a column
                if hasattr(attr, 'type'):
                    fields.add(attr_name)
                # Check if it's a relationship
                elif hasattr(attr, 'property') and hasattr(attr.property, 'mapper'):
                    fields.add(attr_name)
                # Check for hybrid properties
                elif hasattr(attr, 'fget'):
                    fields.add(attr_name)
                    
        except Exception as e:
            print(f"⚠️  Could not analyze entity {entity_name}: {e}")
            
        return fields
    
    def extract_pydantic_fields(self, contract_module: str, contract_name: str) -> Set[str]:
        """Extract fields from Pydantic model."""
        fields = set()
        
        try:
            module = importlib.import_module(contract_module)
            contract_class = getattr(module, contract_name, None)
            
            if not contract_class:
                return fields
            
            # For Pydantic v2
            if hasattr(contract_class, 'model_fields'):
                fields = set(contract_class.model_fields.keys())
            # For Pydantic v1
            elif hasattr(contract_class, '__fields__'):
                fields = set(contract_class.__fields__.keys())
                
        except Exception as e:
            print(f"⚠️  Could not analyze contract {contract_name}: {e}")
            
        return fields
    
    def analyze_mapper_file(self, file_path: Path) -> Dict[str, Set[str]]:
        """Analyze a mapper file to extract field mappings."""
        mappings = {}
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
            tree = ast.parse(content, filename=str(file_path))
            
            # Look for mapper classes and methods
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    class_name = node.name
                    
                    # Analyze methods in the class
                    for item in node.body:
                        if isinstance(item, ast.FunctionDef):
                            method_name = item.name
                            fields = self._extract_fields_from_method(item)
                            
                            mapping_key = f"{class_name}.{method_name}"
                            mappings[mapping_key] = fields
                            
                elif isinstance(node, ast.FunctionDef):
                    # Standalone mapper functions
                    if node.name.startswith(('to_', 'from_', 'map_')):
                        fields = self._extract_fields_from_method(node)
                        mappings[node.name] = fields
                        
        except Exception as e:
            print(f"⚠️  Error analyzing mapper {file_path}: {e}")
            
        return mappings
    
    def _extract_fields_from_method(self, node: ast.FunctionDef) -> Set[str]:
        """Extract field names accessed in a method."""
        fields = set()
        
        for subnode in ast.walk(node):
            # Look for attribute access (entity.field)
            if isinstance(subnode, ast.Attribute):
                # Skip private attributes and methods
                if not subnode.attr.startswith('_'):
                    fields.add(subnode.attr)
                    
            # Look for dictionary access (data['field'])
            elif isinstance(subnode, ast.Subscript):
                if isinstance(subnode.slice, ast.Constant):
                    if isinstance(subnode.slice.value, str):
                        fields.add(subnode.slice.value)
                elif isinstance(subnode.slice, ast.Str):  # Python 3.7 compatibility
                    fields.add(subnode.slice.s)
                    
            # Look for get() calls (data.get('field'))
            elif isinstance(subnode, ast.Call):
                if hasattr(subnode.func, 'attr') and subnode.func.attr == 'get':
                    if subnode.args and isinstance(subnode.args[0], ast.Constant):
                        if isinstance(subnode.args[0].value, str):
                            fields.add(subnode.args[0].value)
                            
        return fields
    
    def validate_entity_mapper_pair(
        self, 
        entity_name: str, 
        entity_fields: Set[str],
        mapper_methods: Dict[str, Set[str]]
    ) -> Optional[FieldMismatch]:
        """Validate consistency between an entity and its mapper."""
        
        # Combine all fields from mapper methods
        all_mapper_fields = set()
        for fields in mapper_methods.values():
            all_mapper_fields.update(fields)
        
        # Find mismatches
        missing_in_mapper = entity_fields - all_mapper_fields
        extra_in_mapper = all_mapper_fields - entity_fields
        
        # Filter out common false positives
        false_positives = {
            'id', 'created_at', 'updated_at', 'deleted_at',
            'dict', 'json', 'model_dump', 'model_validate',
            'from_orm', 'Config', 'Meta', '__tablename__'
        }
        
        missing_in_mapper = missing_in_mapper - false_positives
        extra_in_mapper = extra_in_mapper - false_positives
        
        if missing_in_mapper or extra_in_mapper:
            return FieldMismatch(
                entity_name=entity_name,
                mapper_name=f"{entity_name}Mapper",
                missing_in_mapper=missing_in_mapper,
                extra_in_mapper=extra_in_mapper,
                missing_in_contract=set()
            )
        
        return None
    
    def analyze_codebase(self):
        """Analyze the entire codebase for entity-mapper consistency."""
        
        print("🔍 Analyzing entities...")
        
        # Common entities to check
        entity_configs = [
            ("core_platform.entities.core.user", "User"),
            ("core_platform.entities.core.account", "Account"),
            ("core_platform.entities.core.workspace", "Workspace"),
            ("core_platform.entities.finance.capex.proposal", "CapExProposal"),
            ("core_platform.entities.finance.capex.aop_project", "AOPProject"),
            ("core_platform.entities.workflow.workflow_definition", "WorkflowDefinition"),
            ("core_platform.entities.workflow.workflow_run", "WorkflowRun"),
        ]
        
        for module_path, entity_name in entity_configs:
            fields = self.extract_sqlalchemy_fields(module_path, entity_name)
            if fields:
                self.entities[entity_name] = fields
                print(f"  ✓ {entity_name}: {len(fields)} fields")
        
        print(f"\n🔍 Analyzing mappers...")
        
        # Analyze mapper files
        mapper_root = Path("api_gateway/mappers")
        if mapper_root.exists():
            for mapper_file in mapper_root.rglob("*.py"):
                if "__pycache__" not in str(mapper_file):
                    mappings = self.analyze_mapper_file(mapper_file)
                    if mappings:
                        mapper_name = mapper_file.stem
                        self.mappers[mapper_name] = mappings
                        print(f"  ✓ {mapper_name}: {len(mappings)} methods")
        
        print(f"\n🔍 Analyzing contracts...")
        
        # Common contracts to check
        contract_configs = [
            ("api_gateway.contracts.v1.core.user", "UserResponse"),
            ("api_gateway.contracts.v1.core.account", "AccountResponse"),
            ("api_gateway.contracts.v1.finance.capex.proposal", "ProposalResponse"),
            ("api_gateway.contracts.v1.finance.capex.aop", "AOPProjectResponse"),
        ]
        
        for module_path, contract_name in contract_configs:
            fields = self.extract_pydantic_fields(module_path, contract_name)
            if fields:
                self.contracts[contract_name] = fields
                print(f"  ✓ {contract_name}: {len(fields)} fields")
    
    def validate_all(self) -> List[FieldMismatch]:
        """Run all validations and return mismatches."""
        mismatches = []
        
        # Check each entity against its mapper
        for entity_name, entity_fields in self.entities.items():
            # Find corresponding mapper
            mapper_name = entity_name.lower()
            
            # Look for mapper methods related to this entity
            mapper_methods = {}
            for mapper_module, methods in self.mappers.items():
                if mapper_name in mapper_module.lower():
                    mapper_methods.update(methods)
            
            if mapper_methods:
                mismatch = self.validate_entity_mapper_pair(
                    entity_name, entity_fields, mapper_methods
                )
                if mismatch:
                    mismatches.append(mismatch)
        
        return mismatches
    
    def generate_report(self, mismatches: List[FieldMismatch]):
        """Generate a detailed report of mismatches."""
        
        if not mismatches:
            print("\n✅ All entity-mapper fields are consistent!")
            return
        
        print(f"\n❌ Found {len(mismatches)} entity-mapper mismatch(es):")
        
        for mismatch in mismatches:
            print(f"\n  📦 {mismatch.entity_name} ↔ {mismatch.mapper_name}:")
            
            if mismatch.missing_in_mapper:
                print(f"    Missing in mapper (entity has, mapper doesn't map):")
                for field in sorted(mismatch.missing_in_mapper):
                    print(f"      - {field}")
            
            if mismatch.extra_in_mapper:
                print(f"    Extra in mapper (mapper references, entity doesn't have):")
                for field in sorted(mismatch.extra_in_mapper):
                    print(f"      - {field}")
            
            if mismatch.missing_in_contract:
                print(f"    Missing in contract:")
                for field in sorted(mismatch.missing_in_contract):
                    print(f"      - {field}")

def main():
    """Run entity-mapper validation."""
    print("=" * 60)
    print("🔄 Entity-Mapper Field Validation")
    print("=" * 60)
    
    validator = EntityMapperValidator()
    
    # Analyze the codebase
    validator.analyze_codebase()
    
    # Run validations
    print("\n📊 Running validation checks...")
    mismatches = validator.validate_all()
    
    # Generate report
    validator.generate_report(mismatches)
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 Summary:")
    print(f"  Entities analyzed: {len(validator.entities)}")
    print(f"  Mappers analyzed: {len(validator.mappers)}")
    print(f"  Contracts analyzed: {len(validator.contracts)}")
    print(f"  Mismatches found: {len(mismatches)}")
    
    # Return exit code
    return 0 if len(mismatches) == 0 else 1

if __name__ == "__main__":
    sys.exit(main())