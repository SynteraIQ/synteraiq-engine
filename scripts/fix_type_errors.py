#!/usr/bin/env python3
"""
Automated Type Error Fixer - Fixes common type annotation issues.

This script automatically fixes the most common type errors:
1. no-untyped-def: Adds return type annotations
2. type-arg: Adds generic type parameters
3. assignment: Fixes Optional type hints
"""

import ast
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple, Optional, Set

class TypeAnnotationFixer(ast.NodeTransformer):
    """AST transformer to add missing type annotations."""
    
    def __init__(self, source_lines: List[str]):
        self.source_lines = source_lines
        self.fixes_made = []
    
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        """Add return type annotations to functions without them."""
        # Check if function has return type annotation
        if node.returns is None:
            # Analyze function body to determine return type
            has_return = self._has_return_value(node)
            has_yield = self._has_yield(node)
            
            if has_yield:
                # Generator function
                return_type = "Generator[Any, None, None]"
            elif not has_return:
                # No return statement or only return without value
                return_type = "None"
            else:
                # Has return with value - need to analyze
                return_type = self._infer_return_type(node)
            
            # Record the fix
            self.fixes_made.append({
                'line': node.lineno,
                'type': 'no-untyped-def',
                'function': node.name,
                'return_type': return_type
            })
            
            # Add the return type annotation
            node.returns = ast.parse(return_type).body[0].value
        
        # Continue visiting child nodes
        self.generic_visit(node)
        return node
    
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        """Add return type annotations to async functions."""
        if node.returns is None:
            has_return = self._has_return_value(node)
            
            if not has_return:
                return_type = "None"
            else:
                # Infer the inner type and wrap in Awaitable
                inner_type = self._infer_return_type(node)
                if inner_type != "Any":
                    return_type = f"Awaitable[{inner_type}]"
                else:
                    return_type = "Any"
            
            self.fixes_made.append({
                'line': node.lineno,
                'type': 'no-untyped-def',
                'function': node.name,
                'return_type': return_type
            })
            
            node.returns = ast.parse(return_type).body[0].value
        
        self.generic_visit(node)
        return node
    
    def _has_return_value(self, node: ast.FunctionDef) -> bool:
        """Check if function has return statement with value."""
        for child in ast.walk(node):
            if isinstance(child, ast.Return) and child.value is not None:
                return True
        return False
    
    def _has_yield(self, node: ast.FunctionDef) -> bool:
        """Check if function has yield statement."""
        for child in ast.walk(node):
            if isinstance(child, (ast.Yield, ast.YieldFrom)):
                return True
        return False
    
    def _infer_return_type(self, node: ast.FunctionDef) -> str:
        """Try to infer return type from function body."""
        # Look for return statements
        returns = []
        for child in ast.walk(node):
            if isinstance(child, ast.Return) and child.value:
                returns.append(child.value)
        
        if not returns:
            return "None"
        
        # Try to infer type from return values
        types = set()
        for ret in returns:
            if isinstance(ret, ast.Constant):
                if isinstance(ret.value, bool):
                    types.add("bool")
                elif isinstance(ret.value, int):
                    types.add("int")
                elif isinstance(ret.value, float):
                    types.add("float")
                elif isinstance(ret.value, str):
                    types.add("str")
                elif ret.value is None:
                    types.add("None")
            elif isinstance(ret, ast.Dict):
                types.add("Dict[str, Any]")
            elif isinstance(ret, ast.List):
                types.add("List[Any]")
            elif isinstance(ret, ast.Tuple):
                types.add("Tuple[Any, ...]")
            elif isinstance(ret, ast.Call):
                # Check for common patterns
                if isinstance(ret.func, ast.Name):
                    if ret.func.id in ["dict", "Dict"]:
                        types.add("Dict[str, Any]")
                    elif ret.func.id in ["list", "List"]:
                        types.add("List[Any]")
                    elif ret.func.id in ["set", "Set"]:
                        types.add("Set[Any]")
        
        if len(types) == 1:
            return types.pop()
        elif len(types) > 1:
            if "None" in types:
                types.remove("None")
                if len(types) == 1:
                    return f"Optional[{types.pop()}]"
            return "Any"
        
        return "Any"


def fix_generic_types(content: str) -> Tuple[str, List[dict]]:
    """Fix missing type parameters for generic types."""
    fixes = []
    lines = content.split('\n')
    
    # Patterns to fix
    patterns = [
        (r'\bDict\s*\[?\s*\]?(?!\[)', 'Dict[str, Any]', 'Dict'),
        (r'\bList\s*\[?\s*\]?(?!\[)', 'List[Any]', 'List'),
        (r'\bTuple\s*\[?\s*\]?(?!\[)', 'Tuple[Any, ...]', 'Tuple'),
        (r'\bSet\s*\[?\s*\]?(?!\[)', 'Set[Any]', 'Set'),
        (r'\bType\s*\[?\s*\]?(?!\[)', 'Type[Any]', 'Type'),
        (r'\bdict\s*\[?\s*\]?(?!\[)', 'Dict[str, Any]', 'dict'),
        (r'\blist\s*\[?\s*\]?(?!\[)', 'List[Any]', 'list'),
        (r'\btuple\s*\[?\s*\]?(?!\[)', 'Tuple[Any, ...]', 'tuple'),
    ]
    
    for i, line in enumerate(lines):
        # Skip comments and strings
        if line.strip().startswith('#') or '"""' in line or "'''" in line:
            continue
        
        for pattern, replacement, type_name in patterns:
            # Check if this is a type annotation context
            if re.search(f':\\s*{pattern}', line) or re.search(f'->\s*{pattern}', line):
                original = line
                line = re.sub(pattern, replacement, line)
                if line != original:
                    fixes.append({
                        'line': i + 1,
                        'type': 'type-arg',
                        'original': type_name,
                        'fixed': replacement
                    })
                    lines[i] = line
    
    return '\n'.join(lines), fixes


def fix_optional_types(content: str) -> Tuple[str, List[dict]]:
    """Fix implicit Optional type hints."""
    fixes = []
    lines = content.split('\n')
    
    # Pattern to find function arguments with None defaults but no Optional
    func_pattern = r'def\s+\w+\s*\([^)]*\)'
    arg_pattern = r'(\w+)\s*:\s*([^=,)]+)\s*=\s*None'
    
    for i, line in enumerate(lines):
        if 'def ' in line:
            # Check for arguments with None defaults
            matches = re.finditer(arg_pattern, line)
            for match in matches:
                arg_name = match.group(1)
                type_hint = match.group(2).strip()
                
                # Check if Optional is already used
                if 'Optional' not in type_hint and 'None' not in type_hint and '|' not in type_hint:
                    # Add Optional
                    new_type = f"Optional[{type_hint}]"
                    original = line
                    line = line.replace(f"{arg_name}: {type_hint} = None", 
                                      f"{arg_name}: {new_type} = None")
                    if line != original:
                        fixes.append({
                            'line': i + 1,
                            'type': 'assignment',
                            'arg': arg_name,
                            'original': type_hint,
                            'fixed': new_type
                        })
                        lines[i] = line
    
    return '\n'.join(lines), fixes


def add_missing_imports(content: str, fixes: List[dict]) -> str:
    """Add necessary imports based on fixes made."""
    lines = content.split('\n')
    
    # Determine what imports are needed
    needs_typing = set()
    needs_awaitable = False
    
    for fix in fixes:
        if 'Dict' in str(fix.get('fixed', '')) or 'Dict' in str(fix.get('return_type', '')):
            needs_typing.add('Dict')
        if 'List' in str(fix.get('fixed', '')) or 'List' in str(fix.get('return_type', '')):
            needs_typing.add('List')
        if 'Tuple' in str(fix.get('fixed', '')) or 'Tuple' in str(fix.get('return_type', '')):
            needs_typing.add('Tuple')
        if 'Set' in str(fix.get('fixed', '')) or 'Set' in str(fix.get('return_type', '')):
            needs_typing.add('Set')
        if 'Optional' in str(fix.get('fixed', '')) or 'Optional' in str(fix.get('return_type', '')):
            needs_typing.add('Optional')
        if 'Any' in str(fix.get('fixed', '')) or 'Any' in str(fix.get('return_type', '')):
            needs_typing.add('Any')
        if 'Type' in str(fix.get('fixed', '')) or 'Type' in str(fix.get('return_type', '')):
            needs_typing.add('Type')
        if 'Generator' in str(fix.get('return_type', '')):
            needs_typing.add('Generator')
        if 'Awaitable' in str(fix.get('return_type', '')):
            needs_awaitable = True
    
    # Find where to insert imports
    import_line = -1
    for i, line in enumerate(lines):
        if line.startswith('from typing import'):
            import_line = i
            # Check what's already imported
            existing = line.replace('from typing import', '').strip()
            existing_imports = {imp.strip() for imp in existing.split(',')}
            needs_typing = needs_typing - existing_imports
            
            if needs_typing:
                # Add to existing import
                all_imports = sorted(existing_imports | needs_typing)
                lines[i] = f"from typing import {', '.join(all_imports)}"
            break
        elif line.startswith('import ') or line.startswith('from '):
            import_line = i
    
    # If no typing import exists and we need one
    if import_line == -1 and needs_typing:
        # Add at the beginning after module docstring
        insert_pos = 0
        for i, line in enumerate(lines):
            if line.strip() and not line.startswith('#') and not line.startswith('"""'):
                insert_pos = i
                break
        
        import_stmt = f"from typing import {', '.join(sorted(needs_typing))}"
        lines.insert(insert_pos, import_stmt)
    elif needs_typing and 'from typing import' not in content:
        # Add new typing import after other imports
        import_stmt = f"from typing import {', '.join(sorted(needs_typing))}"
        lines.insert(import_line + 1, import_stmt)
    
    # Add Awaitable import if needed
    if needs_awaitable and 'from typing import' in '\n'.join(lines):
        for i, line in enumerate(lines):
            if 'from typing import' in line and 'Awaitable' not in line:
                imports = re.findall(r'from typing import (.+)', line)[0]
                import_list = [imp.strip() for imp in imports.split(',')]
                if 'Awaitable' not in import_list:
                    import_list.append('Awaitable')
                    lines[i] = f"from typing import {', '.join(sorted(import_list))}"
    
    return '\n'.join(lines)


def fix_file(file_path: Path) -> Tuple[bool, List[dict]]:
    """Fix type errors in a single file."""
    try:
        content = file_path.read_text()
        original_content = content
        all_fixes = []
        
        # Skip if file has # type: ignore at the top
        if content.startswith('# type: ignore'):
            return False, []
        
        # Apply different fixes
        content, fixes = fix_generic_types(content)
        all_fixes.extend(fixes)
        
        content, fixes = fix_optional_types(content)
        all_fixes.extend(fixes)
        
        # Try to fix return type annotations using AST
        try:
            tree = ast.parse(content)
            fixer = TypeAnnotationFixer(content.split('\n'))
            new_tree = fixer.visit(tree)
            
            # Note: AST doesn't preserve formatting perfectly, so we'll do targeted fixes
            if fixer.fixes_made:
                lines = content.split('\n')
                for fix in fixer.fixes_made:
                    line_num = fix['line'] - 1
                    if line_num < len(lines):
                        line = lines[line_num]
                        # Add return type annotation
                        if ' -> ' not in line and 'def ' in line:
                            # Find the closing parenthesis
                            if ':' in line:
                                lines[line_num] = line.replace(':', f" -> {fix['return_type']}:", 1)
                                all_fixes.append(fix)
                
                content = '\n'.join(lines)
        except SyntaxError:
            # If AST parsing fails, skip AST-based fixes
            pass
        
        # Add missing imports
        if all_fixes:
            content = add_missing_imports(content, all_fixes)
        
        # Write back if changes were made
        if content != original_content:
            file_path.write_text(content)
            return True, all_fixes
        
        return False, []
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return False, []


def main():
    """Main function to fix type errors across the codebase."""
    # Get all Python files in api_gateway and core_platform
    api_files = list(Path("api_gateway").rglob("*.py"))
    core_files = list(Path("core_platform").rglob("*.py"))
    all_files = api_files + core_files
    
    print(f"Found {len(all_files)} Python files to process")
    
    total_fixes = 0
    files_fixed = 0
    
    # Process files
    for file_path in all_files:
        fixed, fixes = fix_file(file_path)
        if fixed:
            files_fixed += 1
            total_fixes += len(fixes)
            print(f"✅ Fixed {len(fixes)} issues in {file_path}")
            for fix in fixes[:3]:  # Show first 3 fixes
                print(f"   - Line {fix.get('line', '?')}: {fix.get('type', 'unknown')}")
    
    print("\n" + "="*60)
    print(f"📊 SUMMARY")
    print(f"Files processed: {len(all_files)}")
    print(f"Files fixed: {files_fixed}")
    print(f"Total fixes applied: {total_fixes}")
    print("="*60)
    
    # Run mypy to see improvement
    print("\n🔬 Running type check to verify improvements...")
    result = subprocess.run(
        [sys.executable, "-m", "mypy", "api_gateway", "core_platform", 
         "--ignore-missing-imports", "--show-error-codes", "--no-error-summary"],
        capture_output=True,
        text=True
    )
    
    error_lines = [line for line in result.stdout.split('\n') if 'error:' in line]
    print(f"\n📉 Type errors remaining: {len(error_lines)} (was 2,156)")
    
    # Count by type
    error_types = {}
    for line in error_lines:
        if '[' in line and ']' in line:
            error_code = line.split('[')[-1].split(']')[0]
            error_types[error_code] = error_types.get(error_code, 0) + 1
    
    print("\nTop remaining error types:")
    for error_type, count in sorted(error_types.items(), key=lambda x: x[1], reverse=True)[:5]:
        print(f"  - {error_type}: {count}")


if __name__ == "__main__":
    main()