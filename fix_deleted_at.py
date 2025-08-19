#!/usr/bin/env python3
"""
Quick script to remove all deleted_at references from the codebase
"""
import os
import re

def fix_file(filepath):
    """Remove deleted_at references from a file."""
    with open(filepath, 'r') as f:
        content = f.read()
    
    original = content
    
    # Pattern to match deleted_at conditions in queries
    patterns = [
        # Remove entire line with deleted_at condition
        r',\s*\w+\.deleted_at\.is_\(None\)',
        r'\w+\.deleted_at\.is_\(None\),?\s*',
        # Remove deleted_at column definitions
        r'deleted_at = Column\([^)]+\).*\n',
        r'deleted_by = Column\([^)]+\).*\n',
        # Remove deleted_at from select statements
        r',\s*deleted_at',
        r'deleted_at,\s*',
        # Remove comments about deleted fields
        r'#.*deleted.*\n',
    ]
    
    for pattern in patterns:
        content = re.sub(pattern, '', content)
    
    # Clean up multiple blank lines
    content = re.sub(r'\n\s*\n\s*\n', '\n\n', content)
    
    if content != original:
        with open(filepath, 'w') as f:
            f.write(content)
        print(f"Fixed: {filepath}")
        return True
    return False

def main():
    """Fix all Python files in key directories."""
    dirs_to_fix = [
        'core_platform/services',
        'core_platform/repositories',
        'api_gateway/routers',
    ]
    
    fixed_count = 0
    for dir_path in dirs_to_fix:
        for root, dirs, files in os.walk(dir_path):
            for file in files:
                if file.endswith('.py'):
                    filepath = os.path.join(root, file)
                    if fix_file(filepath):
                        fixed_count += 1
    
    print(f"\nFixed {fixed_count} files")

if __name__ == '__main__':
    main()