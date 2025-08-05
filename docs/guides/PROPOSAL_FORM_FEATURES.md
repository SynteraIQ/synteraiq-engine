# CapEx Proposal Form - New Features

## Overview

The CapEx proposal form has been enhanced with new features to support better budget management and proposal tracking.

## New Features

### 1. Category Selection (Budgeted/Unbudgeted)

- **Budgeted**: Proposals linked to existing AOP (Annual Operating Plan) projects
- **Unbudgeted**: New proposals not covered by existing budget

### 2. Dynamic Proposal Name Field

- **When "Budgeted" is selected**: Shows dropdown with available AOP projects
- **When "Unbudgeted" is selected**: Shows editable text input
- Automatically populates project name, department, and amount when AOP project is selected

### 3. Budget Available Display

- Shows the available budget from the selected AOP project
- Read-only field that displays when a budgeted project is selected
- Format: `$1,000,000` (formatted with commas)

### 4. Expected ROI Field

- **Type**: Number input (percentage)
- **Range**: 0-1000%
- **Purpose**: Track expected return on investment
- **Example**: `15` for 15% ROI

### 5. Cost Details Field

- **Type**: JSON textarea
- **Purpose**: Detailed cost breakdown
- **Format**: JSON or plain text
- **Example**:
```json
{
  "hardware": 50000,
  "software": 25000,
  "implementation": 30000,
  "training": 10000,
  "total": 115000
}
```

### 6. File Attachments

- **Supported formats**: PDF, DOC, DOCX, XLSX, XLS, CSV, JPG, PNG
- **Max file size**: 25MB per file
- **Multiple files**: Yes
- **Drag & drop**: Supported
- **Preview**: Shows selected files with size information

## Database Changes

### New Columns Added

1. **`expected_roi`** (NUMERIC(5,2))
   - Stores ROI percentage
   - Nullable field

2. **`cost_details`** (JSON)
   - Stores detailed cost breakdown
   - Flexible JSON structure

3. **`attachments`** (JSON)
   - Stores file attachment metadata
   - Includes filename, size, type, upload date

### Migration

Run the migration script to add new columns:

```bash
# Activate virtual environment
source venv/bin/activate

# Run migration
python3 run_migration.py
```

## API Endpoints

### New AOP Projects Endpoint

```
GET /capex/aop/projects-for-proposals
```

**Response**:
```json
{
  "success": true,
  "projects": [
    {
      "id": "uuid",
      "project_name": "Infrastructure Upgrade",
      "department": "IT",
      "budget_amount": 500000,
      "budget_available": 500000,
      "project_type": "infrastructure",
      "description": "Annual infrastructure upgrade",
      "fiscal_year": 2024,
      "priority": "high"
    }
  ],
  "total": 1
}
```

### Updated Proposal Endpoints

All proposal endpoints now support the new fields:

- `POST /capex/proposals/` - Create proposal
- `GET /capex/proposals/` - List proposals
- `GET /capex/proposals/{id}` - Get proposal details
- `PUT /capex/proposals/{id}` - Update proposal

## Frontend Implementation

### Form Behavior

1. **Category Selection**:
   - Changes form behavior based on selection
   - Clears/resets relevant fields when switching

2. **AOP Project Selection**:
   - Auto-populates project name, department, amount
   - Shows budget available
   - Sets category to "budgeted"

3. **File Upload**:
   - Drag & drop interface
   - File validation
   - Preview of selected files

### State Management

```typescript
interface CapExProposalCreate {
  project_name: string;
  department: string;
  amount: number;
  description?: string;
  aop_project_id?: string;
  project_type?: 'infrastructure' | 'software' | 'equipment' | 'building' | 'technology' | 'other';
  category?: 'budgeted' | 'unbudgeted';
  risk_level?: 'low' | 'medium' | 'high' | 'critical';
  timeline_months?: number;
  start_date?: string;
  end_date?: string;
  business_case?: string;
  expected_roi?: number;
  cost_details?: Record<string, any>;
  attachments?: Array<Record<string, any>>;
}
```

## Usage Examples

### Creating a Budgeted Proposal

1. Select "Budgeted" category
2. Choose AOP project from dropdown
3. Form auto-populates with project details
4. Adjust amount if needed
5. Fill in additional details (ROI, cost breakdown, etc.)
6. Upload attachments
7. Submit

### Creating an Unbudgeted Proposal

1. Select "Unbudgeted" category
2. Enter proposal name manually
3. Fill in all required fields
4. Add cost details and ROI
5. Upload supporting documents
6. Submit

## Validation Rules

- **Category**: Required, must be "budgeted" or "unbudgeted"
- **Proposal Name**: Required, auto-filled for budgeted proposals
- **Amount**: Required, must be > 0
- **Department**: Required
- **Expected ROI**: Optional, 0-1000%
- **Cost Details**: Optional, JSON format preferred
- **Attachments**: Optional, max 25MB per file

## Error Handling

- **Invalid JSON**: Cost details field accepts plain text if JSON is invalid
- **File Size**: Shows error for files > 25MB
- **File Type**: Shows error for unsupported file types
- **AOP Project**: Shows error if selected project doesn't exist
- **Required Fields**: Form validation prevents submission without required fields

## Future Enhancements

1. **Budget Tracking**: Track remaining budget after proposals are approved
2. **File Storage**: Integrate with cloud storage for file attachments
3. **Cost Templates**: Predefined cost breakdown templates
4. **ROI Calculator**: Built-in ROI calculation tools
5. **Approval Workflow**: Enhanced workflow based on proposal type
