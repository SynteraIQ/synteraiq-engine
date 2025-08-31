#!/usr/bin/env python3
"""
Circular Import Detector for SynteraIQ Engine
Detects circular dependencies in the codebase
"""

import ast
import sys
from pathlib import Path
from typing import Dict, Set, List, Tuple
from collections import defaultdict, deque

class CircularImportDetector:
    def __init__(self, root_path: Path = Path(".")):
        self.root_path = root_path
        self.import_graph: Dict[str, Set[str]] = defaultdict(set)
        self.module_locations: Dict[str, Path] = {}
        
    def analyze_file(self, file_path: Path) -> Set[str]:
        """Extract all imports from a Python file."""
        imports = set()
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
            # Skip empty files
            if not content.strip():
                return imports
                
            tree = ast.parse(content, filename=str(file_path))
            
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.add(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        # Handle relative imports
                        if node.level > 0:
                            # Relative import - resolve to absolute
                            module_parts = self.path_to_module(file_path).split('.')
                            if node.level <= len(module_parts):
                                parent_parts = module_parts[:-node.level]
                                if node.module:
                                    imports.add('.'.join(parent_parts + [node.module]))
                                else:
                                    imports.add('.'.join(parent_parts))
                        else:
                            imports.add(node.module)
                            
        except SyntaxError as e:
            print(f"⚠️  Syntax error in {file_path}: {e}")
        except Exception as e:
            print(f"⚠️  Error analyzing {file_path}: {e}")
            
        return imports
    
    def path_to_module(self, file_path: Path) -> str:
        """Convert file path to module name."""
        try:
            # Get relative path from root
            relative = file_path.relative_to(self.root_path)
            
            # Remove .py extension and convert to module notation
            parts = list(relative.parts)
            if parts[-1].endswith('.py'):
                parts[-1] = parts[-1][:-3]
            
            # Skip __init__.py
            if parts[-1] == '__init__':
                parts = parts[:-1]
                
            return '.'.join(parts)
        except ValueError:
            return str(file_path)
    
    def build_import_graph(self):
        """Build a directed graph of all imports."""
        print("🔍 Analyzing Python files...")
        
        # First pass: collect all modules
        py_files = []
        for py_file in self.root_path.rglob("*.py"):
            # Skip virtual environments and cache
            if any(skip in str(py_file) for skip in ["venv", "__pycache__", ".git", "node_modules"]):
                continue
            
            # Skip test files for now
            if "test" in str(py_file).lower():
                continue
                
            py_files.append(py_file)
            module_name = self.path_to_module(py_file)
            self.module_locations[module_name] = py_file
        
        print(f"  Found {len(py_files)} Python files")
        
        # Second pass: build import graph
        for py_file in py_files:
            module_name = self.path_to_module(py_file)
            imports = self.analyze_file(py_file)
            
            # Filter to only internal imports
            internal_prefixes = ("core_platform", "api_gateway", "flow", "llm", "assistants")
            
            for imported in imports:
                if any(imported.startswith(prefix) for prefix in internal_prefixes):
                    # Only add edge if the imported module exists in our codebase
                    if imported in self.module_locations or any(
                        existing.startswith(imported + ".") 
                        for existing in self.module_locations
                    ):
                        self.import_graph[module_name].add(imported)
    
    def find_cycles_dfs(self) -> List[List[str]]:
        """Find all cycles using DFS with backtracking."""
        cycles = []
        visited = set()
        rec_stack = []
        
        def dfs(node: str, path: List[str]) -> None:
            if node in path:
                # Found a cycle
                cycle_start = path.index(node)
                cycle = path[cycle_start:] + [node]
                # Normalize cycle to start with smallest element
                min_idx = cycle.index(min(cycle))
                normalized = cycle[min_idx:] + cycle[:min_idx]
                if normalized not in cycles:
                    cycles.append(normalized)
                return
            
            if node in visited:
                return
                
            visited.add(node)
            path.append(node)
            
            for neighbor in self.import_graph.get(node, []):
                dfs(neighbor, path[:])
            
            path.pop()
        
        # Start DFS from each node
        for node in self.import_graph:
            if node not in visited:
                dfs(node, [])
        
        return cycles
    
    def find_all_import_chains(self, max_depth: int = 5) -> Dict[str, List[List[str]]]:
        """Find all import chains to detect potential issues."""
        chains = defaultdict(list)
        
        for start_module in self.import_graph:
            visited = set()
            queue = deque([(start_module, [start_module])])
            
            while queue:
                current, path = queue.popleft()
                
                if len(path) > max_depth:
                    continue
                
                if current in visited:
                    continue
                    
                visited.add(current)
                
                for imported in self.import_graph.get(current, []):
                    new_path = path + [imported]
                    
                    # Check if this creates a cycle
                    if imported in path:
                        chains[start_module].append(new_path)
                    else:
                        queue.append((imported, new_path))
        
        return chains
    
    def analyze_layer_violations(self) -> List[str]:
        """Check for layer dependency violations."""
        violations = []
        
        # Infrastructure modules that can be imported from anywhere
        infrastructure_modules = [
            "core_platform.config",
            "core_platform.db.async_session",
            "core_platform.db",
            "api_gateway.dependencies",
            "api_gateway.middleware",
            "api_gateway.utils",
            "api_gateway.validators",
            "api_gateway.constants",
            "core_platform.utils",
            "core_platform.auth",
            "core_platform.exceptions",
            "core_platform.constants"
        ]
        
        layer_rules = {
            "api_gateway.routers": ["api_gateway.contracts", "api_gateway.mappers", "core_platform.services"],
            "api_gateway.mappers": ["api_gateway.contracts", "api_gateway.mappers", "core_platform.entities"],  # Mappers can import other mappers
            "api_gateway.contracts": ["api_gateway.contracts"],  # Contracts can import other contracts
            "core_platform.services": ["core_platform.repositories", "core_platform.entities", "core_platform.services"],
            "core_platform.repositories": ["core_platform.repositories", "core_platform.entities"],  # Repositories can import other repositories
            "core_platform.entities": ["core_platform.entities"],  # Entities can import other entities
        }
        
        for module, imports in self.import_graph.items():
            # Determine module's layer
            module_layer = None
            for layer in layer_rules:
                if module.startswith(layer):
                    module_layer = layer
                    break
            
            if not module_layer:
                continue
            
            allowed = layer_rules[module_layer]
            
            for imported in imports:
                # Skip infrastructure modules - they can be imported from anywhere
                if any(imported.startswith(infra) for infra in infrastructure_modules):
                    continue
                
                # Check if import is allowed
                import_allowed = any(
                    imported.startswith(prefix) 
                    for prefix in allowed
                )
                
                # Check if it's an internal import that violates rules
                if not import_allowed and any(
                    imported.startswith(prefix) 
                    for prefix in ["api_gateway", "core_platform"]
                ):
                    # Special case: repositories can be in services for DI
                    if "repositories" in imported and "services" in module:
                        continue
                        
                    violations.append(
                        f"{module} → {imported} (allowed: {', '.join(allowed) or 'none'})"
                    )
        
        return violations

def main():
    """Run circular import detection."""
    print("=" * 60)
    print("🔄 Circular Import Detection")
    print("=" * 60)
    
    detector = CircularImportDetector()
    detector.build_import_graph()
    
    # Find circular imports
    print("\n📊 Analyzing import graph...")
    cycles = detector.find_cycles_dfs()
    
    if cycles:
        print(f"\n🔴 Found {len(cycles)} circular import(s):")
        for i, cycle in enumerate(cycles, 1):
            print(f"\n  Cycle {i}:")
            for j in range(len(cycle) - 1):
                print(f"    {cycle[j]}")
                print(f"      ↓")
            print(f"    {cycle[-1]} (cycle completes)")
            
            # Show file locations
            print("\n  Files involved:")
            for module in cycle[:-1]:  # Exclude duplicate last element
                if module in detector.module_locations:
                    print(f"    - {detector.module_locations[module]}")
    else:
        print("\n✅ No circular imports detected!")
    
    # Check layer violations
    print("\n📋 Checking layer dependencies...")
    violations = detector.analyze_layer_violations()
    
    if violations:
        print(f"\n⚠️  Found {len(violations)} layer violation(s):")
        for violation in violations[:10]:  # Show first 10
            print(f"  - {violation}")
        if len(violations) > 10:
            print(f"  ... and {len(violations) - 10} more")
    else:
        print("✅ All layer dependencies are correct!")
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 Summary:")
    print(f"  Total modules analyzed: {len(detector.module_locations)}")
    print(f"  Total import edges: {sum(len(imports) for imports in detector.import_graph.values())}")
    print(f"  Circular imports: {len(cycles)}")
    print(f"  Layer violations: {len(violations)}")
    
    # Return exit code
    return 0 if (len(cycles) == 0 and len(violations) == 0) else 1

if __name__ == "__main__":
    sys.exit(main())