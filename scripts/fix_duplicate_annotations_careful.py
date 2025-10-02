#!/usr/bin/env python3
"""
Carefully fix duplicate type annotations without breaking the code.
This script only fixes specific known patterns that are definitely wrong.
"""

import re
from pathlib import Path
from typing import List, Tuple

def fix_duplicate_annotations(file_path: Path) -> int:
    """Fix duplicate type annotations in a file."""
    try:
        content = file_path.read_text()
        original = content
        fixes = 0
        
        # Very specific patterns that are definitely wrong
        patterns = [
            # Dict[str, Any] -> Dict[str, Any]
            (r'Dict\[str, Any\]str, Any\]', 'Dict[str, Any]'),
            
            # Dict[str, something] -> Dict[str, something]
            (r'Dict\[str, Any\]str, ([A-Za-z_\[\]]+)\]', r'Dict[str, \1]'),
            
            # List[str] -> List[str]
            (r'List\[Any\]str\]', 'List[str]'),
            
            # List[Dict[str, Any]] -> List[Dict[str, Any]]
            (r'List\[Any\]Dict\[str, Any\]\]', 'List[Dict[str, Any]]'),
            
            # List[something] -> List[something]  
            (r'List\[Any\]([A-Za-z_\[\], ]+)\]', r'List[\1]'),
            
            # Tuple[Any, -> Tuple[Any,
            (r'Tuple\[Any, \.\.\.\]Any,', 'Tuple[Any,'),
            
            # Dict[str, -> Dict[str,
            (r'Dict\[Any\]str,', 'Dict[str,'),
            
            # Type[Any] -> Type[Any]
            (r'Type\[Any\]Any\]', 'Type[Any]'),
            
            # Set[Any] -> Set[Any]
            (r'Set\[Any\]Any\]', 'Set[Any]'),
        ]
        
        for pattern, replacement in patterns:
            new_content = re.sub(pattern, replacement, content)
            if new_content != content:
                fixes += re.subn(pattern, replacement, content)[1]
                content = new_content
        
        if content != original:
            file_path.write_text(content)
            return fixes
        
        return 0
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return 0


def main():
    """Fix duplicate annotations in all Python files."""
    # Find all Python files
    all_files = list(Path(".").rglob("*.py"))
    
    print(f"Checking {len(all_files)} files for duplicate annotations...")
    
    total_fixes = 0
    files_fixed = 0
    
    for file_path in all_files:
        # Skip virtual env and cache
        if 'venv' in str(file_path) or '__pycache__' in str(file_path):
            continue
            
        fixes = fix_duplicate_annotations(file_path)
        if fixes > 0:
            files_fixed += 1
            total_fixes += fixes
            print(f"✅ Fixed {fixes} issues in {file_path}")
    
    print(f"\nFixed {total_fixes} duplicate annotations in {files_fixed} files")
    
    # Show remaining issues
    import subprocess
    result = subprocess.run(
        ["grep", "-r", "Dict\\[str, Any\\]str", ".", "--include=*.py"],
        capture_output=True,
        text=True
    )
    
    remaining = len(result.stdout.strip().split('\n')) if result.stdout.strip() else 0
    if remaining > 0:
        print(f"\n⚠️  {remaining} issues may still remain - manual review needed")
        print("Run: grep -r 'Dict\\[str, Any\\]str' . --include='*.py'")


if __name__ == "__main__":
    main()