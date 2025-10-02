#!/usr/bin/env python3
"""
Fix duplicate type annotations created by the automatic fixer.
"""

import re
from pathlib import Path

def fix_duplicate_annotations(file_path: Path) -> int:
    """Fix duplicate type annotations in a file."""
    try:
        content = file_path.read_text()
        original = content
        fixes = 0
        
        # Pattern to find duplicate type annotations
        patterns = [
            # Dict[str, Any] -> Dict[str, Any]
            (r'Dict\[str, Any\]str, Any\]', 'Dict[str, Any]'),
            # List[str] -> List[str] 
            (r'List\[Any\]str\]', 'List[str]'),
            # List[Dict[str, Any]] -> List[Dict[str, Any]]
            (r'List\[Any\]Dict\[str, Any\]\]', 'List[Dict[str, Any]]'),
            # List[Any] -> List[Any]
            (r'List\[Any\]Any\]', 'List[Any]'),
            # Dict[str, Any] (without closing bracket) -> Dict[str, Any]
            (r'Dict\[str, Any\]str, Any(?!\])', 'Dict[str, Any]'),
            # List[Any]of -> List (in comments)
            (r'List\[Any\]of', 'List of'),
            # More generic patterns for Any] suffix duplicates
            (r'List\[Any\]([A-Za-z_]+)\]', r'List[\1]'),
            (r'Dict\[Any\]([A-Za-z_]+), Any\]', r'Dict[\1, Any]'),
            # Tuple patterns
            (r'Tuple\[Any, \.\.\.\]Any, \.\.\.\]', r'Tuple[Any, ...]'),
            # Type[Any] -> Type[Any]
            (r'Type\[Any\]Any\]', r'Type[Any]'),
            # Set[Any] -> Set[Any]
            (r'Set\[Any\]Any\]', r'Set[Any]'),
        ]
        
        for pattern, replacement in patterns:
            if re.search(pattern, content):
                content = re.sub(pattern, replacement, content)
                fixes += 1
        
        if content != original:
            file_path.write_text(content)
            return fixes
        
        return 0
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return 0


def main():
    """Fix all duplicate annotations in the codebase."""
    # Find all Python files
    api_files = list(Path("api_gateway").rglob("*.py"))
    core_files = list(Path("core_platform").rglob("*.py"))
    all_files = api_files + core_files
    
    print(f"Checking {len(all_files)} files for duplicate annotations...")
    
    total_fixes = 0
    files_fixed = 0
    
    for file_path in all_files:
        fixes = fix_duplicate_annotations(file_path)
        if fixes > 0:
            files_fixed += 1
            total_fixes += fixes
            print(f"✅ Fixed {fixes} issues in {file_path}")
    
    print(f"\nFixed {total_fixes} duplicate annotations in {files_fixed} files")


if __name__ == "__main__":
    main()