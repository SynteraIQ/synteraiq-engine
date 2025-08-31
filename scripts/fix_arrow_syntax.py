#!/usr/bin/env python3
"""
Fix arrow syntax errors introduced by the automatic type fixer.
Pattern: parameter: should be parameter: Type
"""

import re
from pathlib import Path

def fix_arrow_syntax(file_path: Path) -> int:
    """Fix arrow syntax errors in a file."""
    try:
        content = file_path.read_text()
        original = content
        fixes = 0
        
        # Fix patterns like: (param: ...)
        # Should be: (param: Type)
        pattern = r'(\w+) -> (\w+):'
        
        # Find all matches
        for match in re.finditer(pattern, content):
            param_name = match.group(1)
            type_name = match.group(2)
            
            # Common misplaced return types
            if type_name in ['None', 'Any', 'Dict', 'List', 'Tuple', 'Optional', 'Union', 
                           'bool', 'str', 'int', 'float', 'UUID', 'Type', 'Callable',
                           'Awaitable', 'AsyncGenerator', 'Generator']:
                # This is likely a misplaced return type
                old = f"{param_name} -> {type_name}:"
                new = f"{param_name}:"
                content = content.replace(old, new)
                fixes += 1
        
        # Fix more specific patterns
        # Pattern: def func(param: Type) should be def func(param: Type) -> None
        pattern2 = r'def (\w+)\((.*?) -> None: (\w+)\)'
        matches = re.findall(pattern2, content)
        for func_name, params, param_type in matches:
            old = f"def {func_name}({params} -> None: {param_type})"
            new = f"def {func_name}({params}: {param_type}) -> None"
            content = content.replace(old, new)
            fixes += 1
        
        # Pattern: (self, param: ActualType)
        pattern3 = r'\(([^)]*) -> (\w+): ([^)]+)\)'
        for match in re.finditer(pattern3, content):
            params = match.group(1)
            wrong_type = match.group(2)
            actual_type = match.group(3)
            
            # Check if this looks like a parameter definition
            if ',' in params or params.startswith('self'):
                old = f"({params} -> {wrong_type}: {actual_type})"
                new = f"({params}: {actual_type})"
                content = content.replace(old, new, 1)
                fixes += 1
        
        if content != original:
            file_path.write_text(content)
            return fixes
        
        return 0
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return 0


def main():
    """Fix arrow syntax errors in all Python files."""
    # Find all Python files
    all_files = list(Path(".").rglob("*.py"))
    
    print(f"Checking {len(all_files)} files for arrow syntax errors...")
    
    total_fixes = 0
    files_fixed = 0
    
    for file_path in all_files:
        # Skip virtual env and cache
        if 'venv' in str(file_path) or '__pycache__' in str(file_path):
            continue
            
        fixes = fix_arrow_syntax(file_path)
        if fixes > 0:
            files_fixed += 1
            total_fixes += fixes
            print(f"✅ Fixed {fixes} issues in {file_path}")
    
    print(f"\nFixed {total_fixes} arrow syntax errors in {files_fixed} files")


if __name__ == "__main__":
    main()