#!/usr/bin/env python3
"""
Script to validate that all entity computed properties are properly mapped to contracts

Usage:
    python scripts/validate_entity_contract_mappings.py
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api_gateway.contracts.v1.mappers.finance import validate_all_mappers


def main():
    """Run validation on all entity-to-contract mappers"""
    
    print("\n🔍 Validating Entity-to-Contract Mappings...")
    print("This ensures all computed properties from entities are available in API contracts\n")
    
    results = validate_all_mappers()
    
    # Check if there are any issues
    has_issues = False
    
    for mapper_name, validation in results.items():
        if validation["unmapped_computed"] or validation["unmapped_fields"] or validation["missing_in_contract"]:
            has_issues = True
    
    if has_issues:
        print("\n⚠️  VALIDATION ISSUES FOUND")
        print("Please update the mappers or contracts to resolve these issues.")
        sys.exit(1)
    else:
        print("\n✅ ALL MAPPINGS VALIDATED SUCCESSFULLY")
        print("All entity properties and computed fields are properly mapped to contracts.")
        sys.exit(0)


if __name__ == "__main__":
    main()