#!/usr/bin/env python3
"""
Create test files for Postman attachment testing.
"""

import os
from pathlib import Path

def create_test_files():
    """Create sample files for testing attachments."""
    
    # Create test_files directory
    test_dir = Path("test_files")
    test_dir.mkdir(exist_ok=True)
    
    # Create sample text files (simulating different document types)
    files = {
        "sow.pdf": "This is a sample Statement of Work document.\nProject: Equipment Purchase\nScope: Installation and configuration",
        "estimate.xlsx": "Item,Quantity,Unit Price,Total\nServer,5,10000,50000\nStorage,2,5000,10000\nTotal,,,60000",
        "technical_specs.pdf": "Technical Specifications\n\nCPU: Intel Xeon\nRAM: 128GB\nStorage: 10TB SSD",
        "vendor_quote.pdf": "Official Quote #Q-2024-001\n\nTotal: $75,000\nValidity: 30 days",
        "supporting_doc1.pdf": "Supporting Document 1\n\nAdditional technical details...",
        "supporting_doc2.pdf": "Supporting Document 2\n\nCompliance information...",
        "contract.pdf": "Service Contract\n\nTerms and conditions...",
    }
    
    for filename, content in files.items():
        filepath = test_dir / filename
        with open(filepath, 'w') as f:
            f.write(content)
        print(f"✅ Created: {filepath}")
    
    print(f"\n📁 Test files created in: {test_dir.absolute()}")
    print("\n📮 You can now use these files in Postman for attachment testing.")
    print("   In Postman, select these files when testing attachment endpoints.")

if __name__ == "__main__":
    create_test_files()