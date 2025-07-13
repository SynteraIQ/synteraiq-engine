#!/usr/bin/env python3
import os
import re
import glob

def fix_imports_in_file(file_path):
    """Fix relative imports in a Python file"""
    with open(file_path, 'r') as f:
        content = f.read()
    
    # Fix relative imports
    # Replace from ..models with from models
    content = re.sub(r'from \.\.models\.', 'from models.', content)
    content = re.sub(r'from \.\.schemas\.', 'from schemas.', content)
    content = re.sub(r'from \.\.services\.', 'from services.', content)
    content = re.sub(r'from \.\.db\.', 'from db.', content)
    content = re.sub(r'from \.\.config\.', 'from config.', content)
    content = re.sub(r'from \.\.middleware\.', 'from middleware.', content)
    content = re.sub(r'from \.\.routers\.', 'from routers.', content)
    content = re.sub(r'from \.\.database', 'from db.database', content)
    
    with open(file_path, 'w') as f:
        f.write(content)
    
    print(f"Fixed imports in {file_path}")

def main():
    """Fix imports in all Python files in the apps/api directory"""
    api_dir = "apps/api"
    
    # Find all Python files
    python_files = []
    for root, dirs, files in os.walk(api_dir):
        for file in files:
            if file.endswith('.py'):
                python_files.append(os.path.join(root, file))
    
    # Fix imports in each file
    for file_path in python_files:
        fix_imports_in_file(file_path)
    
    print(f"Fixed imports in {len(python_files)} files")

if __name__ == "__main__":
    main() 