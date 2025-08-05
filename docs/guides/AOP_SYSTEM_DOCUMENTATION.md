# AOP (Annual Operating Plan) System Documentation

## 📋 Overview

The AOP (Annual Operating Plan) system is a comprehensive solution for managing annual capital expenditure planning and tracking. It handles both static project metadata and dynamic financial data that changes yearly.

## 🏗️ Database Architecture

### Core Tables

#### 1. `aop_projects` - Static Project Metadata
Contains project information that doesn't change frequently:

```sql
-- Static fields (don't change yearly)
project_no, dept, project_name, project_description, project_type,
nature_of_project, priority, io_wbs_issued, wbs_number, covered_in_mytp,
project_background, project_category, project_status
```

#### 2. `aop_financial_data` - Dynamic Financial Data
Contains financial information that changes yearly:

```sql
-- Financial fields (change yearly)
project_cost_inr_lacs, spent_till_fy24, prev_approved_bplan_total_fy25_29,
fy25_actuals_till_nov, fy25_estimated_dec_to_mar, fy25_actual_likely,
balance_project_value, previously_approved_value_fy25,
value_fy26, value_fy27, value_fy28, value_fy29, value_fy30,
total_current_bplan_fy26_30, balance
```

### Reference Tables

- `aop_project_categories` - Project categorization
- `aop_project_types` - Project type definitions
- `aop_project_statuses` - Project status tracking
- `aop_departments` - Department definitions
- `aop_upload_batches` - File upload tracking

## 📊 Data Structure

### Static Project Metadata (13 fields)

| Field | Type | Description | Example |
|-------|------|-------------|---------|
| `project_no` | VARCHAR(50) | Unique project identifier | PRJ-2024-001 |
| `dept` | VARCHAR(100) | Department responsible | IT |
| `project_name` | VARCHAR(255) | Project name | Server Infrastructure Upgrade |
| `project_description` | TEXT | Detailed description | Upgrade server infrastructure... |
| `project_type` | VARCHAR(100) | Type of project | Infrastructure |
| `nature_of_project` | VARCHAR(100) | Project nature | New Development |
| `priority` | VARCHAR(50) | Project priority | High |
| `io_wbs_issued` | BOOLEAN | WBS issuance status | TRUE |
| `wbs_number` | VARCHAR(50) | WBS identifier | WBS-2024-001 |
| `covered_in_mytp` | BOOLEAN | MYTP coverage status | FALSE |
| `project_background` | TEXT | Project background | Historical context... |
| `project_category` | VARCHAR(100) | Project category | Capital Investment |
| `project_status` | VARCHAR(50) | Current status | Active |

### Financial Data (15 fields)

| Field | Type | Description | Unit |
|-------|------|-------------|------|
| `project_cost_inr_lacs` | DECIMAL(15,2) | Total project cost | INR Lacs |
| `spent_till_fy24` | DECIMAL(15,2) | Amount spent till FY24 | INR Lacs |
| `prev_approved_bplan_total_fy25_29` | DECIMAL(15,2) | Previously approved budget | INR Lacs |
| `fy25_actuals_till_nov` | DECIMAL(15,2) | FY25 actuals till November | INR Lacs |
| `fy25_estimated_dec_to_mar` | DECIMAL(15,2) | FY25 estimated Dec-Mar | INR Lacs |
| `fy25_actual_likely` | DECIMAL(15,2) | FY25 likely actuals | INR Lacs |
| `balance_project_value` | DECIMAL(15,2) | Remaining project value | INR Lacs |
| `previously_approved_value_fy25` | DECIMAL(15,2) | Previously approved FY25 | INR Lacs |
| `value_fy26` | DECIMAL(15,2) | Budget for FY26 | INR Lacs |
| `value_fy27` | DECIMAL(15,2) | Budget for FY27 | INR Lacs |
| `value_fy28` | DECIMAL(15,2) | Budget for FY28 | INR Lacs |
| `value_fy29` | DECIMAL(15,2) | Budget for FY29 | INR Lacs |
| `value_fy30` | DECIMAL(15,2) | Budget for FY30 | INR Lacs |
| `total_current_bplan_fy26_30` | DECIMAL(15,2) | Total current plan FY26-30 | INR Lacs |
| `balance` | DECIMAL(15,2) | Overall balance | INR Lacs |

## 🔄 Workflow

### 1. Excel Upload Process
```
Excel File → Validation → Parse → Store in Database
```

### 2. Data Processing
- **Static Data**: Stored in `aop_projects` table
- **Financial Data**: Stored in `aop_financial_data` table with fiscal year
- **Validation**: Check required fields and data types
- **Error Handling**: Track failed imports in `aop_upload_batches`

### 3. Multi-Year Support
- Each project can have multiple financial records (one per fiscal year)
- Historical data is preserved
- Current year data is easily accessible via views

## 📈 Key Features

### 1. Multi-Tenant Architecture
- All tables scoped by `account_id` and `organization_id`
- Data isolation between different organizations

### 2. Audit Trail
- `created_at`, `updated_at`, `created_by` fields
- Track who created/modified records

### 3. Performance Optimization
- Indexes on frequently queried fields
- Views for common queries
- Efficient data retrieval

### 4. Data Validation
- Required field validation
- Data type validation
- Business rule validation

## 🎯 Use Cases

### 1. Annual Planning
- Upload AOP Excel files
- Review and approve projects
- Track budget allocations

### 2. Budget Tracking
- Monitor actual vs. planned spending
- Track project progress
- Generate reports

### 3. Multi-Year Planning
- Plan projects across multiple fiscal years
- Track historical data
- Forecast future requirements

### 4. Department Management
- Organize projects by department
- Track department-wise spending
- Generate department reports

## 📊 Reporting Views

### 1. `aop_projects_current_fy`
- Shows current fiscal year financial data
- Combines static and financial information
- Easy access to current project status

### 2. `aop_department_summary`
- Department-wise project summary
- Total projects, costs, and spending
- Average project costs by department

## 🔧 API Endpoints

### File Upload
- `POST /capex/intake/upload-aop` - Upload AOP Excel file
- `GET /capex/intake/template` - Download Excel template

### Project Management
- `GET /capex/aop/projects` - List AOP projects
- `GET /capex/aop/projects/{id}` - Get specific project
- `PUT /capex/aop/projects/{id}` - Update project
- `DELETE /capex/aop/projects/{id}` - Delete project

### Financial Data
- `GET /capex/aop/financial/{project_id}` - Get financial data
- `PUT /capex/aop/financial/{project_id}` - Update financial data
- `GET /capex/aop/financial/summary` - Financial summary

### Reporting
- `GET /capex/aop/reports/department` - Department reports
- `GET /capex/aop/reports/fiscal-year` - Fiscal year reports
- `GET /capex/aop/reports/status` - Status reports

## 📋 Excel Template Structure

The Excel template includes all 28 fields:

### Static Metadata (Columns A-M)
1. project_no
2. dept
3. project_name
4. project_description
5. project_type
6. nature_of_project
7. priority
8. io_wbs_issued
9. wbs_number
10. covered_in_mytp
11. project_background
12. project_category
13. project_status

### Financial Data (Columns N-AB)
14. project_cost_inr_lacs
15. spent_till_fy24
16. prev_approved_bplan_total_fy25_29
17. fy25_actuals_till_nov
18. fy25_estimated_dec_to_mar
19. fy25_actual_likely
20. balance_project_value
21. previously_approved_value_fy25
22. value_fy26
23. value_fy27
24. value_fy28
25. value_fy29
26. value_fy30
27. total_current_bplan_fy26_30
28. balance

## 🚀 Implementation Steps

### 1. Database Setup
```bash
# Run the database schema
psql -U username -d database_name -f aop_database_design.sql
```

### 2. Create Excel Template
```bash
python3 create_comprehensive_aop_template.py
```

### 3. Test Upload
```bash
# Test with sample data
curl -X POST "http://localhost:5001/capex/intake/upload-aop" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@comprehensive_aop_template_*.xlsx"
```

### 4. Verify Data
```sql
-- Check uploaded projects
SELECT * FROM aop_projects;

-- Check financial data
SELECT * FROM aop_financial_data;

-- Check current fiscal year view
SELECT * FROM aop_projects_current_fy;
```

## 🔍 Troubleshooting

### Common Issues

1. **Missing Required Columns**
   - Ensure Excel file has all required columns
   - Check column names match exactly

2. **Data Type Errors**
   - Financial fields must be numeric
   - Boolean fields must be TRUE/FALSE

3. **Duplicate Projects**
   - Check `project_no` uniqueness
   - Verify WBS number uniqueness

4. **Multi-Tenant Issues**
   - Ensure proper account/organization scoping
   - Check user permissions

## 📞 Support

For technical support or questions about the AOP system:
- Check the API documentation
- Review the database schema
- Test with sample data
- Contact the development team
