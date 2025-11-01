#!/usr/bin/env python3
"""
Pagination Pattern Checker

Validates that routers follow the standardized pagination pattern using build_paginated_response().

Usage:
    python scripts/check_pagination_pattern.py

Output:
    - ✅ Green: Router follows standard pattern
    - ⚠️  Yellow: Router has pagination but not using helper
    - ℹ️  Blue: Router has no pagination (OK)
    - ❌ Red: Error reading/parsing router
"""

import os
import re
import sys
from pathlib import Path
from typing import List, Dict, Tuple

# ANSI color codes
GREEN = '\033[92m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RED = '\033[91m'
BOLD = '\033[1m'
RESET = '\033[0m'


def check_router_file(filepath: Path) -> Tuple[str, str, List[str]]:
    """
    Check if a router file follows the pagination pattern.

    Returns:
        Tuple of (status, message, issues)
        status: 'ok', 'needs_update', 'no_pagination', 'error'
    """
    try:
        content = filepath.read_text()

        # Check if file has pagination
        has_page_query = re.search(r'page\s*[:=]\s*(?:int\s*=\s*)?Query\s*\(', content)
        has_page_size_query = re.search(r'page_size\s*[:=]\s*(?:int\s*=\s*)?Query\s*\(', content)

        if not (has_page_query and has_page_size_query):
            return ('no_pagination', 'No pagination detected', [])

        # Check if using pagination helper
        has_helper_import = 'from api_gateway.utils.pagination_helper import build_paginated_response' in content
        has_helper_usage = 'build_paginated_response(' in content

        if has_helper_import and has_helper_usage:
            return ('ok', 'Using pagination helper ✓', [])

        # Has pagination but not using helper
        issues = []

        if not has_helper_import:
            issues.append('Missing import: from api_gateway.utils.pagination_helper import build_paginated_response')

        if not has_helper_usage:
            # Check for manual pagination patterns
            if re.search(r'total_pages\s*=\s*\(.*\+.*page_size.*\)', content):
                issues.append('Manual pagination calculation found (should use build_paginated_response)')
            if re.search(r'has_next\s*=\s*page\s*<\s*total_pages', content):
                issues.append('Manual has_next calculation (should use build_paginated_response)')
            if re.search(r'"pagination":\s*\{', content):
                issues.append('Manual pagination dict construction (should use build_paginated_response)')

        return ('needs_update', 'Has pagination but not using helper', issues)

    except Exception as e:
        return ('error', f'Error reading file: {str(e)}', [])


def scan_routers(base_dir: Path) -> Dict[str, List[Tuple[Path, str, str, List[str]]]]:
    """
    Scan all router files and categorize them.

    Returns:
        Dict with categories as keys and list of (filepath, status, message, issues) as values
    """
    results = {
        'ok': [],
        'needs_update': [],
        'no_pagination': [],
        'error': []
    }

    # Find all router files
    router_dirs = [
        base_dir / 'api_gateway' / 'routers' / 'core',
        base_dir / 'api_gateway' / 'routers' / 'finance' / 'capex',
        base_dir / 'api_gateway' / 'routers' / 'knowledge',
        base_dir / 'api_gateway' / 'routers' / 'workflow',
    ]

    for router_dir in router_dirs:
        if not router_dir.exists():
            continue

        for router_file in router_dir.glob('*.py'):
            if router_file.name.startswith('__'):
                continue

            status, message, issues = check_router_file(router_file)
            relative_path = router_file.relative_to(base_dir)
            results[status].append((relative_path, status, message, issues))

    return results


def print_results(results: Dict[str, List[Tuple[Path, str, str, List[str]]]]):
    """Print formatted results."""

    print(f"\n{BOLD}📊 Pagination Pattern Check Results{RESET}\n")
    print("=" * 80)

    # Print OK routers
    if results['ok']:
        print(f"\n{GREEN}{BOLD}✅ Routers Following Standard Pattern ({len(results['ok'])}){RESET}")
        print("-" * 80)
        for filepath, _, message, _ in sorted(results['ok']):
            print(f"  {GREEN}✅{RESET} {filepath}")

    # Print routers needing updates
    if results['needs_update']:
        print(f"\n{YELLOW}{BOLD}⚠️  Routers Needing Updates ({len(results['needs_update'])}){RESET}")
        print("-" * 80)
        for filepath, _, message, issues in sorted(results['needs_update']):
            print(f"  {YELLOW}⚠️ {RESET} {filepath}")
            print(f"     {message}")
            if issues:
                for issue in issues:
                    print(f"     • {issue}")
            print()

    # Print routers with no pagination
    if results['no_pagination']:
        print(f"\n{BLUE}{BOLD}ℹ️  Routers Without Pagination ({len(results['no_pagination'])}){RESET}")
        print("-" * 80)
        for filepath, _, message, _ in sorted(results['no_pagination']):
            print(f"  {BLUE}ℹ️ {RESET} {filepath}")

    # Print errors
    if results['error']:
        print(f"\n{RED}{BOLD}❌ Errors ({len(results['error'])}){RESET}")
        print("-" * 80)
        for filepath, _, message, _ in sorted(results['error']):
            print(f"  {RED}❌{RESET} {filepath}")
            print(f"     {message}")

    # Summary
    print("\n" + "=" * 80)
    print(f"\n{BOLD}Summary:{RESET}")
    print(f"  ✅ Following standard: {GREEN}{len(results['ok'])}{RESET}")
    print(f"  ⚠️  Need updates: {YELLOW}{len(results['needs_update'])}{RESET}")
    print(f"  ℹ️  No pagination: {BLUE}{len(results['no_pagination'])}{RESET}")
    print(f"  ❌ Errors: {RED}{len(results['error'])}{RESET}")
    print()

    # Exit code
    if results['needs_update'] or results['error']:
        print(f"{YELLOW}⚠️  Some routers need attention{RESET}\n")
        return 1
    else:
        print(f"{GREEN}✅ All routers with pagination follow the standard pattern{RESET}\n")
        return 0


def main():
    """Main entry point."""
    # Find project root
    script_dir = Path(__file__).parent
    project_root = script_dir.parent

    if not (project_root / 'api_gateway').exists():
        print(f"{RED}Error: Could not find api_gateway directory{RESET}")
        print(f"Looking in: {project_root}")
        sys.exit(1)

    print(f"{BOLD}Scanning routers in: {project_root}{RESET}")

    results = scan_routers(project_root)
    exit_code = print_results(results)

    sys.exit(exit_code)


if __name__ == '__main__':
    main()

