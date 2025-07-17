#!/usr/bin/env python3
"""
Create AOP Excel Template
Generates a sample AOP Excel file for testing the upload functionality
"""

import pandas as pd
from datetime import datetime

def create_aop_template():
    """Create a sample AOP Excel template"""
    
    # Sample AOP data
    sample_data = {
        'Department': [
            'IT',
            'Finance', 
            'Operations',
            'HR',
            'Marketing',
            'IT',
            'Finance',
            'Operations'
        ],
        'Project Name': [
            'Server Infrastructure Upgrade',
            'Financial Management System',
            'Warehouse Automation',
            'HR Portal Development',
            'Digital Marketing Platform',
            'Network Security Enhancement',
            'Budget Planning Tool',
            'Supply Chain Optimization'
        ],
        'Budget Amount': [
            150000.00,
            75000.00,
            200000.00,
            45000.00,
            60000.00,
            90000.00,
            35000.00,
            180000.00
        ],
        'Project Type': [
            'Infrastructure',
            'Software',
            'Equipment',
            'Software',
            'Software',
            'Infrastructure',
            'Software',
            'Equipment'
        ],
        'Priority': [
            'High',
            'Medium',
            'High',
            'Low',
            'Medium',
            'High',
            'Medium',
            'High'
        ],
        'Fiscal Year': [
            2024,
            2024,
            2024,
            2024,
            2024,
            2024,
            2024,
            2024
        ],
        'Description': [
            'Upgrade server infrastructure for better performance and reliability',
            'Implement new financial management system for better reporting',
            'Automate warehouse operations for improved efficiency',
            'Develop comprehensive HR portal for employee self-service',
            'Launch digital marketing platform for better customer engagement',
            'Enhance network security with latest security protocols',
            'Develop budget planning and forecasting tool',
            'Optimize supply chain processes for cost reduction'
        ]
    }
    
    # Create DataFrame
    df = pd.DataFrame(sample_data)
    
    # Save to Excel
    filename = f'aop_template_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    df.to_excel(filename, index=False, sheet_name='AOP Projects')
    
    print(f"✅ AOP template created: {filename}")
    print(f"📊 Sample data includes {len(df)} projects across {df['Department'].nunique()} departments")
    print(f"💰 Total budget: ${df['Budget Amount'].sum():,.2f}")
    
    return filename

if __name__ == "__main__":
    create_aop_template() 