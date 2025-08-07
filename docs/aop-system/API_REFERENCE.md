# AOP System API Reference

## Base URL
```
http://localhost:8000/api/v1/finance/aop
```

## Authentication
All endpoints require JWT Bearer token:
```http
Authorization: Bearer <jwt_token>
```

---

## Endpoints

### 1. Upload AOP Projects

Upload Excel or CSV file containing AOP project data.

**Endpoint:** `POST /upload`

**Content-Type:** `multipart/form-data`

**Request Body:**
| Field | Type | Required | Description |
|-------|------|----------|-------------|
| file | File | Yes | Excel (.xlsx, .xls) or CSV file |
| version_note | String | No | Optional note for this version (max 500 chars) |

**Response:** `200 OK`
```json
{
  "success": true,
  "version": 8,
  "version_note": "Q1 2025 Budget Upload",
  "projects_created": 15,
  "projects_updated": 0,
  "projects_skipped": 3,
  "total_rows": 18,
  "errors": [
    "Row 5: Missing required fields: Department",
    "Row 12: Invalid budget amount (must be > 0)"
  ],
  "processing_time": 1.234,
  "uploaded_by": "f57cad2e-2476-4cb5-9c23-cf25abee2f8c",
  "uploaded_at": "2025-08-06T19:30:01.273864"
}
```

**Error Responses:**
- `400 Bad Request` - Invalid file format or validation errors
- `401 Unauthorized` - Invalid or missing token
- `413 Request Entity Too Large` - File exceeds 10MB limit
- `500 Internal Server Error` - Server processing error

**cURL Example:**
```bash
curl -X POST http://localhost:8000/api/v1/finance/aop/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@projects.xlsx" \
  -F "version_note=Q1 2025 Budget Update"
```

---

### 2. List AOP Projects

Retrieve list of AOP projects with optional filters.

**Endpoint:** `GET /projects`

**Query Parameters:**
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| dept_id | UUID | No | Filter by department ID |
| status | String | No | Filter by status (draft, submitted, under_review, approved, rejected, on_hold, completed) |
| type | String | No | Filter by type (growth, maintenance, replacement, regulatory, strategic) |
| priority | String | No | Filter by priority (critical, high, medium, low) |
| min_budget | Float | No | Minimum total budget (≥ 0) |
| max_budget | Float | No | Maximum total budget (≥ 0) |
| limit | Integer | No | Max results per page (1-500, default: 100) |
| offset | Integer | No | Number of results to skip (default: 0) |

**Response:** `200 OK`
```json
[
  {
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "project_no": "IT-2025-001",
    "name": "Cloud Infrastructure Migration",
    "description": "Migrate on-premise infrastructure to cloud",
    "dept_id": "9cff5964-ba67-412c-8da1-fd9e7d8149b1",
    "type": "growth",
    "nature": "new",
    "priority": "high",
    "status": "draft",
    "version": 7,
    "total_budget": 2500000.0,
    "years": [
      {
        "fiscal_year": 2025,
        "planned": 1000000.0,
        "approved": 900000.0,
        "actuals": 0.0,
        "likely": 1000000.0
      },
      {
        "fiscal_year": 2026,
        "planned": 1000000.0,
        "approved": 0.0,
        "actuals": 0.0,
        "likely": 1000000.0
      },
      {
        "fiscal_year": 2027,
        "planned": 500000.0,
        "approved": 0.0,
        "actuals": 0.0,
        "likely": 500000.0
      }
    ],
    "created_at": "2025-01-15T10:00:00Z",
    "updated_at": "2025-01-15T10:00:00Z"
  }
]
```

**cURL Example:**
```bash
# Get all projects
curl -X GET "http://localhost:8000/api/v1/finance/aop/projects" \
  -H "Authorization: Bearer $TOKEN"

# Filter by department and status
curl -X GET "http://localhost:8000/api/v1/finance/aop/projects?dept_id=9cff5964-ba67-412c-8da1-fd9e7d8149b1&status=draft" \
  -H "Authorization: Bearer $TOKEN"

# Filter by budget range
curl -X GET "http://localhost:8000/api/v1/finance/aop/projects?min_budget=500000&max_budget=2000000" \
  -H "Authorization: Bearer $TOKEN"
```

---

### 3. Get Dashboard Metrics

Retrieve comprehensive dashboard metrics for AOP projects.

**Endpoint:** `GET /dashboard`

**Query Parameters:**
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| dept_id | UUID | No | Filter metrics by specific department |

**Response:** `200 OK`
```json
{
  "total_projects": 42,
  "total_budget": 25000000.0,
  "by_department": [
    {
      "dept_id": "9cff5964-ba67-412c-8da1-fd9e7d8149b1",
      "dept_name": "IT Department",
      "project_count": 15,
      "total_budget": 8000000.0
    },
    {
      "dept_id": "a123b456-c789-012d-e345-678901234567",
      "dept_name": "Finance",
      "project_count": 10,
      "total_budget": 5000000.0
    }
  ],
  "by_status": {
    "draft": 20,
    "submitted": 15,
    "approved": 7
  },
  "by_type": {
    "growth": 25,
    "maintenance": 10,
    "regulatory": 5,
    "strategic": 2
  },
  "by_priority": {
    "critical": 5,
    "high": 15,
    "medium": 20,
    "low": 2
  },
  "latest_version": 8
}
```

**cURL Example:**
```bash
# Get overall metrics
curl -X GET "http://localhost:8000/api/v1/finance/aop/dashboard" \
  -H "Authorization: Bearer $TOKEN"

# Get metrics for specific department
curl -X GET "http://localhost:8000/api/v1/finance/aop/dashboard?dept_id=9cff5964-ba67-412c-8da1-fd9e7d8149b1" \
  -H "Authorization: Bearer $TOKEN"
```

---

### 4. Download Upload Template

Download Excel template with sample data and instructions.

**Endpoint:** `GET /export/template`

**Response:** `200 OK`
- Content-Type: `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
- Content-Disposition: `attachment; filename=aop_upload_template.xlsx`

**Response Body:** Excel file with three sheets:
1. **AOP Projects** - Sample data with all columns
2. **Instructions** - Field descriptions and requirements
3. **Valid Values** - Allowed values for enum fields

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/aop/export/template" \
  -H "Authorization: Bearer $TOKEN" \
  -o aop_template.xlsx
```

---

### 5. Get Projects Summary

Get quick summary statistics of all projects.

**Endpoint:** `GET /projects/summary`

**Response:** `200 OK`
```json
{
  "total_projects": 42,
  "total_budget": 25000000.0,
  "by_status": {
    "draft": 20,
    "submitted": 15,
    "approved": 7
  },
  "average_budget": 595238.10
}
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/aop/projects/summary" \
  -H "Authorization: Bearer $TOKEN"
```

---

### 6. Health Check

Check if AOP service is healthy and operational.

**Endpoint:** `GET /health`

**Response:** `200 OK`
```json
{
  "status": "healthy",
  "service": "aop-management",
  "version": "1.0.0"
}
```

**cURL Example:**
```bash
curl -X GET "http://localhost:8000/api/v1/finance/aop/health" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Error Response Format

All error responses follow this structure:

```json
{
  "detail": "Error message describing what went wrong",
  "code": "ERROR_CODE",
  "errors": [
    "Specific error 1",
    "Specific error 2"
  ]
}
```

### Common Error Codes

| Status Code | Error | Description |
|-------------|-------|-------------|
| 400 | BAD_REQUEST | Invalid request parameters or file format |
| 401 | UNAUTHORIZED | Missing or invalid authentication token |
| 403 | FORBIDDEN | User lacks permission for this resource |
| 413 | FILE_TOO_LARGE | Upload file exceeds 10MB limit |
| 422 | UNPROCESSABLE_ENTITY | Request understood but contains invalid data |
| 500 | INTERNAL_ERROR | Server processing error |

---

## Rate Limiting

Currently no rate limiting is implemented. In production, consider:
- 100 requests per minute per user
- 10 upload requests per hour per user
- 1000 read requests per hour per user

---

## Pagination

For endpoints returning lists:
- Default page size: 100 items
- Maximum page size: 500 items
- Use `limit` and `offset` parameters for pagination

Example pagination:
```bash
# First page (items 1-100)
GET /projects?limit=100&offset=0

# Second page (items 101-200)
GET /projects?limit=100&offset=100

# Third page (items 201-300)
GET /projects?limit=100&offset=200
```

---

## File Upload Specifications

### Supported Formats
- CSV (.csv)
- Excel 2007+ (.xlsx)
- Excel 97-2003 (.xls)

### Size Limits
- Maximum file size: 10MB
- Maximum rows: ~5000 (depends on data)
- Maximum columns: 50

### Required Columns
1. **Project Name** - Unique within department
2. **Department** - Must exist in system
3. **Cost** - Total budget (positive number)

### Optional Columns
- Project No
- Description
- Type
- Nature
- Priority
- Category
- WBS Number
- FY20XX_Planned
- FY20XX_Approved
- FY20XX_Actuals

### Column Name Variations
The system recognizes multiple variations:
- Project Name: "Project Name", "Name", "PROJECT_NAME"
- Department: "Department", "Dept", "DEPARTMENT"
- Cost: "Cost", "Budget", "Total Cost", "Amount"

---

## Webhook Events (Future)

Planned webhook events for integration:

```json
{
  "event": "aop.upload.completed",
  "account_id": "uuid",
  "user_id": "uuid",
  "version": 8,
  "projects_created": 15,
  "timestamp": "2025-08-06T19:30:01Z"
}
```

---

## SDK Examples

### Python
```python
import requests

class AOPClient:
    def __init__(self, base_url, token):
        self.base_url = base_url
        self.headers = {"Authorization": f"Bearer {token}"}
    
    def upload_file(self, file_path, version_note=None):
        with open(file_path, 'rb') as f:
            files = {'file': f}
            data = {'version_note': version_note} if version_note else {}
            response = requests.post(
                f"{self.base_url}/upload",
                headers=self.headers,
                files=files,
                data=data
            )
        return response.json()
    
    def get_dashboard(self):
        response = requests.get(
            f"{self.base_url}/dashboard",
            headers=self.headers
        )
        return response.json()

# Usage
client = AOPClient("http://localhost:8000/api/v1/finance/aop", token)
result = client.upload_file("projects.xlsx", "Q1 2025 Update")
print(f"Uploaded version {result['version']}")
```

### JavaScript/TypeScript
```typescript
class AOPClient {
  constructor(
    private baseUrl: string,
    private token: string
  ) {}

  async uploadFile(file: File, versionNote?: string): Promise<any> {
    const formData = new FormData();
    formData.append('file', file);
    if (versionNote) {
      formData.append('version_note', versionNote);
    }

    const response = await fetch(`${this.baseUrl}/upload`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${this.token}`
      },
      body: formData
    });

    return response.json();
  }

  async getDashboard(): Promise<any> {
    const response = await fetch(`${this.baseUrl}/dashboard`, {
      headers: {
        'Authorization': `Bearer ${this.token}`
      }
    });

    return response.json();
  }
}

// Usage
const client = new AOPClient('http://localhost:8000/api/v1/finance/aop', token);
const result = await client.uploadFile(file, 'Q1 2025 Update');
console.log(`Uploaded version ${result.version}`);
```

---

## Testing Endpoints

### Postman Collection
Import the collection from: `/postman/AOP_Management_Collection.json`

### Example Test Sequence
```bash
# 1. Authenticate
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Test@123"}' \
  | jq -r '.access_token')

# 2. Download template
curl -X GET http://localhost:8000/api/v1/finance/aop/export/template \
  -H "Authorization: Bearer $TOKEN" \
  -o template.xlsx

# 3. Upload projects
curl -X POST http://localhost:8000/api/v1/finance/aop/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@projects.xlsx" \
  -F "version_note=Initial upload"

# 4. View dashboard
curl -X GET http://localhost:8000/api/v1/finance/aop/dashboard \
  -H "Authorization: Bearer $TOKEN" | jq

# 5. List projects
curl -X GET http://localhost:8000/api/v1/finance/aop/projects \
  -H "Authorization: Bearer $TOKEN" | jq
```

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2025-08-06 | Initial release with upload, list, dashboard |
| 1.1.0 | TBD | Add approval workflow |
| 1.2.0 | TBD | Add version comparison |
| 2.0.0 | TBD | GraphQL support |