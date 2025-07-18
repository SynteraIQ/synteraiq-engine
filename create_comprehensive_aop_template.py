#!/usr/bin/env python3
"""
Create Comprehensive AOP Excel Template
Generates a sample AOP Excel file with all the specified fields for testing
"""

import pandas as pd
from datetime import datetime
import random

def create_comprehensive_aop_template():
    """Create a comprehensive AOP Excel template with all specified fields"""
    
    # Sample departments
    departments = ['IT', 'Finance', 'Operations', 'HR', 'Marketing', 'Engineering', 'Facilities']
    
    # Sample project types
    project_types = ['Infrastructure', 'Software', 'Equipment', 'Process Improvement', 'Technology Upgrade']
    
    # Sample project categories
    project_categories = ['Capital Investment', 'Technology', 'Infrastructure', 'Process', 'Equipment']
    
    # Sample project statuses
    project_statuses = ['Active', 'On Hold', 'Completed', 'Planning']
    
    # Sample priorities
    priorities = ['High', 'Medium', 'Low']
    
    # Generate sample data
    sample_data = []
    
    for i in range(1, 21):  # 20 sample projects
        project = {
            # Static Project Metadata
            'project_no': f'PRJ-{2024}-{i:03d}',
            'dept': random.choice(departments),
            'project_name': f'Sample Project {i} - {random.choice(["Infrastructure", "Software", "Equipment"])}',
            'project_description': f'This is a sample project description for project {i}. It includes various components and deliverables.',
            'project_type': random.choice(project_types),
            'nature_of_project': random.choice(['New Development', 'Upgrade', 'Replacement', 'Enhancement']),
            'priority': random.choice(priorities),
            'io_wbs_issued': random.choice([True, False]),
            'wbs_number': f'WBS-{2024}-{i:03d}' if random.choice([True, False]) else None,
            'covered_in_mytp': random.choice([True, False]),
            'project_background': f'Project {i} background information and context for the initiative.',
            'project_category': random.choice(project_categories),
            'project_status': random.choice(project_statuses),
            
            # Financial Data (in INR Lacs)
            'project_cost_inr_lacs': round(random.uniform(50, 500), 2),
            'spent_till_fy24': round(random.uniform(0, 100), 2),
            'prev_approved_bplan_total_fy25_29': round(random.uniform(200, 800), 2),
            'fy25_actuals_till_nov': round(random.uniform(10, 50), 2),
            'fy25_estimated_dec_to_mar': round(random.uniform(20, 80), 2),
            'fy25_actual_likely': round(random.uniform(30, 100), 2),
            'balance_project_value': round(random.uniform(100, 400), 2),
            'previously_approved_value_fy25': round(random.uniform(50, 150), 2),
            'value_fy26': round(random.uniform(30, 120), 2),
            'value_fy27': round(random.uniform(20, 100), 2),
            'value_fy28': round(random.uniform(15, 80), 2),
            'value_fy29': round(random.uniform(10, 60), 2),
            'value_fy30': round(random.uniform(5, 40), 2),
            'total_current_bplan_fy26_30': round(random.uniform(80, 300), 2),
            'balance': round(random.uniform(50, 200), 2),
        }
        sample_data.append(project)
    
    # Create DataFrame
    df = pd.DataFrame(sample_data)
    
    # Reorder columns for better readability
    column_order = [
        # Static Project Metadata
        'project_no', 'dept', 'project_name', 'project_description', 'project_type', 
        'nature_of_project', 'priority', 'io_wbs_issued', 'wbs_number', 'covered_in_mytp',
        'project_background', 'project_category', 'project_status',
        
        # Financial Data
        'project_cost_inr_lacs', 'spent_till_fy24', 'prev_approved_bplan_total_fy25_29',
        'fy25_actuals_till_nov', 'fy25_estimated_dec_to_mar', 'fy25_actual_likely',
        'balance_project_value', 'previously_approved_value_fy25',
        'value_fy26', 'value_fy27', 'value_fy28', 'value_fy29', 'value_fy30',
        'total_current_bplan_fy26_30', 'balance'
    ]
    
    df = df[column_order]
    
    # Save to Excel with formatting
    filename = f'comprehensive_aop_template_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    
    with pd.ExcelWriter(filename, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='AOP Projects', index=False)
        
        # Get the workbook and worksheet
        workbook = writer.book
        worksheet = writer.sheets['AOP Projects']
        
        # Auto-adjust column widths
        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[column_letter].width = adjusted_width
    
    print(f"✅ Comprehensive AOP template created: {filename}")
    print(f"📊 Sample data includes {len(df)} projects across {df['dept'].nunique()} departments")
    print(f"💰 Total project cost: ₹{df['project_cost_inr_lacs'].sum():,.2f} Lacs")
    print(f"📋 Total columns: {len(df.columns)}")
    print(f"📋 Static metadata columns: 13")
    print(f"📋 Financial data columns: 15")
    
    # Print column information
    print(f"\n📋 Column Details:")
    print(f"Static Metadata:")
    for i, col in enumerate(df.columns[:13], 1):
        print(f"  {i:2d}. {col}")
    
    print(f"\nFinancial Data:")
    for i, col in enumerate(df.columns[13:], 1):
        print(f"  {i:2d}. {col}")
    
    return filename

if __name__ == "__main__":
    create_comprehensive_aop_template() 