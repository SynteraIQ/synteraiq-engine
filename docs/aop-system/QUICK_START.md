# AOP System Quick Start Guide

## 🚀 5-Minute Setup

### Step 1: Start the Server
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
./venv/bin/uvicorn api_gateway.main:app --reload --port 8000
```

### Step 2: Get Authentication Token
```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Test@123"}' \
  | jq -r '.access_token')

echo "Token acquired: ${TOKEN:0:20}..."
```

### Step 3: Upload Your First File

#### Option A: Use Sample Data
```bash
# Download template
curl -X GET http://localhost:8000/api/v1/finance/aop/export/template \
  -H "Authorization: Bearer $TOKEN" \
  -o sample.xlsx

# Upload it
curl -X POST http://localhost:8000/api/v1/finance/aop/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@sample.xlsx" \
  -F "version_note=My first upload"
```

#### Option B: Create Simple CSV
```bash
# Create CSV file
cat > projects.csv << EOF
Project Name,Department,Cost,Type,Priority
Cloud Migration,IT Department,2500000,growth,high
ERP Upgrade,Finance,1500000,maintenance,critical
Security Enhancement,Security,3000000,regulatory,critical
EOF

# Upload it
curl -X POST http://localhost:8000/api/v1/finance/aop/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@projects.csv" \
  -F "version_note=Quick test upload"
```

### Step 4: View Your Data

#### Check Dashboard
```bash
curl -X GET http://localhost:8000/api/v1/finance/aop/dashboard \
  -H "Authorization: Bearer $TOKEN" | jq
```

Expected output:
```json
{
  "total_projects": 3,
  "total_budget": 7000000.0,
  "latest_version": 1,
  "by_department": [...]
}
```

#### List Projects
```bash
curl -X GET http://localhost:8000/api/v1/finance/aop/projects \
  -H "Authorization: Bearer $TOKEN" | jq '.[0]'
```

---

## 📊 Sample Excel File Format

Create an Excel file with this structure:

| Project Name | Department | Cost | Type | Nature | Priority | Description | FY2025_Planned | FY2025_Approved |
|-------------|------------|------|------|--------|----------|-------------|----------------|-----------------|
| Infrastructure Upgrade | IT Department | 2500000 | growth | new | high | Upgrade data center | 1000000 | 900000 |
| Compliance System | Finance | 1500000 | regulatory | new | critical | SOX compliance | 750000 | 750000 |
| Office Renovation | Operations | 800000 | replacement | refurbishment | medium | Renovate HQ | 400000 | 350000 |

Save as `projects.xlsx` and upload!

---

## 🔍 Common Operations

### Filter Projects by Department
```bash
# First, get department IDs
curl -X GET http://localhost:8000/api/v1/finance/aop/dashboard \
  -H "Authorization: Bearer $TOKEN" | jq '.by_department'

# Then filter
DEPT_ID="5f924e4e-1fcc-403f-a881-93f04e253639"  # IT Department
curl -X GET "http://localhost:8000/api/v1/finance/aop/projects?dept_id=$DEPT_ID" \
  -H "Authorization: Bearer $TOKEN" | jq
```

### Filter by Budget Range
```bash
curl -X GET "http://localhost:8000/api/v1/finance/aop/projects?min_budget=1000000&max_budget=3000000" \
  -H "Authorization: Bearer $TOKEN" | jq
```

### Filter by Status and Priority
```bash
curl -X GET "http://localhost:8000/api/v1/finance/aop/projects?status=draft&priority=critical" \
  -H "Authorization: Bearer $TOKEN" | jq
```

---

## ⚠️ Validation Rules

Your file will be validated for:

### ✅ Required Fields
- **Project Name**: Cannot be empty
- **Department**: Must match existing department
- **Cost**: Must be a positive number

### ❌ Common Errors and Fixes

| Error | Example | Fix |
|-------|---------|-----|
| Missing department | `Row 2: Department 'IT' not found` | Use exact name: "IT Department" |
| Invalid budget | `Row 3: Invalid budget amount (must be > 0)` | Use positive number without symbols |
| Duplicate project | `Row 4: Duplicate project 'ERP' in department 'Finance'` | Use unique name or different department |
| Missing required field | `Row 5: Missing required fields: Cost` | Add the Cost column with valid value |

---

## 🏢 Available Departments

Default departments in test system:
- **IT Department** - Technology projects
- **Finance** - Financial systems
- **Operations** - Operational improvements
- **Security** - Security initiatives
- **Marketing** - Marketing campaigns
- **Corporate HQ** - Corporate projects

---

## 📈 Enum Values

### Project Type
- `growth` - Business growth initiatives
- `maintenance` - System maintenance
- `replacement` - Asset replacement
- `regulatory` - Compliance requirements
- `strategic` - Strategic initiatives

### Project Nature
- `new` - New implementation
- `expansion` - Expanding existing
- `upgrade` - Upgrading systems
- `refurbishment` - Refurbishing assets

### Priority Levels
- `critical` - Mission critical
- `high` - High priority
- `medium` - Normal priority
- `low` - Low priority

### Status Values
- `draft` - Initial state (default)
- `submitted` - Submitted for review
- `under_review` - Being reviewed
- `approved` - Approved for execution
- `rejected` - Rejected
- `on_hold` - Temporarily paused
- `completed` - Finished

---

## 🔧 Troubleshooting

### Problem: "Not authenticated"
```bash
# Get a new token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Test@123"}' \
  | jq -r '.access_token')
```

### Problem: "Department not found"
```bash
# Check available departments
curl -X GET http://localhost:8000/api/v1/finance/aop/dashboard \
  -H "Authorization: Bearer $TOKEN" | jq '.by_department[].dept_name'
```

### Problem: "File too large"
Split your file into multiple uploads (max 10MB per file).

### Problem: Server not responding
```bash
# Check if server is running
curl http://localhost:8000/health

# Restart server
pkill -f uvicorn
./venv/bin/uvicorn api_gateway.main:app --reload --port 8000
```

---

## 📝 Python Script Example

Save as `upload_aop.py`:

```python
#!/usr/bin/env python3
import requests
import json
import sys

# Configuration
BASE_URL = "http://localhost:8000/api/v1"
EMAIL = "test@example.com"
PASSWORD = "Test@123"

def get_token():
    """Login and get JWT token"""
    response = requests.post(
        f"{BASE_URL}/auth/login",
        json={"email": EMAIL, "password": PASSWORD}
    )
    response.raise_for_status()
    return response.json()["access_token"]

def upload_file(token, file_path, version_note=""):
    """Upload AOP file"""
    headers = {"Authorization": f"Bearer {token}"}
    
    with open(file_path, 'rb') as f:
        files = {'file': f}
        data = {'version_note': version_note} if version_note else {}
        
        response = requests.post(
            f"{BASE_URL}/finance/aop/upload",
            headers=headers,
            files=files,
            data=data
        )
    
    response.raise_for_status()
    return response.json()

def get_dashboard(token):
    """Get dashboard metrics"""
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(
        f"{BASE_URL}/finance/aop/dashboard",
        headers=headers
    )
    response.raise_for_status()
    return response.json()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python upload_aop.py <file_path> [version_note]")
        sys.exit(1)
    
    file_path = sys.argv[1]
    version_note = sys.argv[2] if len(sys.argv) > 2 else ""
    
    # Get token
    print("Logging in...")
    token = get_token()
    
    # Upload file
    print(f"Uploading {file_path}...")
    result = upload_file(token, file_path, version_note)
    
    if result["success"]:
        print(f"✅ Upload successful!")
        print(f"  Version: {result['version']}")
        print(f"  Created: {result['projects_created']}")
        print(f"  Skipped: {result['projects_skipped']}")
        
        if result.get("errors"):
            print(f"  ⚠️  Errors: {len(result['errors'])}")
            for error in result["errors"][:5]:
                print(f"    - {error}")
    else:
        print(f"❌ Upload failed!")
        for error in result.get("errors", []):
            print(f"  - {error}")
    
    # Show dashboard
    print("\nDashboard Metrics:")
    dashboard = get_dashboard(token)
    print(f"  Total Projects: {dashboard['total_projects']}")
    print(f"  Total Budget: ${dashboard['total_budget']:,.2f}")
    print(f"  Latest Version: {dashboard['latest_version']}")
```

Usage:
```bash
chmod +x upload_aop.py
./upload_aop.py projects.xlsx "Q1 2025 Budget"
```

---

## 🎯 Next Steps

1. **Explore the API**: Check [API_REFERENCE.md](API_REFERENCE.md)
2. **Understand the architecture**: Read [README.md](README.md)
3. **Load test data**: Run `./venv/bin/python scripts/provision_aop_sample.py`
4. **Try Postman**: Import `/postman/AOP_Management_Collection.json`
5. **Check logs**: Monitor `/tmp/server.log` for debugging

---

## 📚 Resources

- **Main Documentation**: [README.md](README.md)
- **API Reference**: [API_REFERENCE.md](API_REFERENCE.md)
- **Postman Collection**: `/postman/AOP_Management_Collection.json`
- **Sample Data Script**: `/scripts/provision_aop_sample.py`
- **Test Credentials**: `test@example.com` / `Test@123`

---

**Need Help?** Check the troubleshooting section or review server logs at `/tmp/server.log`