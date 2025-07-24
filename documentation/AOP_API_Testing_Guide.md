# Synteraiq AOP API Testing Guide

This guide will help you test the AOP (Annual Operating Plan) API endpoints using Postman.

## 📋 Prerequisites

1. **Postman** installed on your machine
2. **Backend server** running on `http://localhost:5001`
3. **AOP Excel template** for testing file uploads

## 🚀 Quick Start

### 1. Import Postman Collection

1. Open Postman
2. Click **Import** → **File** → Select `Synteraiq_AOP_API.postman_collection.json`
3. The collection will be imported with all endpoints organized by category

### 2. Set Up Environment Variables

The collection uses these variables (already configured):

- `base_url`: `http://localhost:5001`
- `auth_token`: (will be set after getting test token)
- `project_id`: (for specific project operations)
- `proposal_id`: (for specific proposal operations)
- `aop_project_id`: (for linking proposals to AOP projects)

### 3. Get Authentication Token

1. Run **"Get Test Token"** request in the **Authentication** folder
2. Copy the `token` value from the response
3. Set the `auth_token` variable in Postman:
   - Click the **Environment** dropdown (top right)
   - Select **Edit** → **Variables**
   - Set `auth_token` to the token value

## 📁 API Endpoints Overview

### 🔐 Authentication
- **Get Test Token**: Get JWT token for testing
- **Get Current User**: Verify authentication

### 📤 AOP File Upload (Intake)
- **Upload AOP Excel File**: Upload and parse Excel files
- **Download AOP Template**: Get Excel template
- **Get Uploaded AOP Projects**: View projects from uploaded files
- **Get AOP Upload Statistics**: View upload statistics
- **Get Valid Departments**: List available departments

### 📊 AOP Project Management
- **Get AOP Projects**: List all AOP projects with filters
- **Get AOP Project by ID**: Get specific project details
- **Get AOP Departments**: List departments from projects
- **Get AOP Statistics**: Comprehensive project statistics

### 💼 CapEx Proposals
- **Create CapEx Proposal**: Create new proposal (can link to AOP project)
- **Get CapEx Proposals**: List proposals with filters
- **Get CapEx Proposal by ID**: Get specific proposal details

### 🏥 Health & System
- **Health Check**: Verify API is running
- **API Root**: Basic API information

## 🧪 Testing Workflow

### Step 1: Verify API Health
1. Run **"Health Check"** request
2. Should return: `{"status":"healthy","message":"Synteraiq Engine API is running"}`

### Step 2: Get Authentication Token
1. Run **"Get Test Token"** request
2. Copy the token and set `auth_token` variable

### Step 3: Test AOP Template Download
1. Run **"Download AOP Template"** request
2. This should download an Excel file (or use the generated template: `aop_template_20250717_003222.xlsx`)

### Step 4: Upload AOP File
1. Run **"Upload AOP Excel File"** request
2. In the **Body** tab, select **form-data**
3. Add a **file** field and select your Excel file
4. Send the request
5. You should get a response with upload results

### Step 5: View Uploaded Data
1. Run **"Get Uploaded AOP Projects"** to see projects from the file
2. Run **"Get AOP Upload Statistics"** to see summary statistics

### Step 6: Test AOP Project Management
1. Run **"Get AOP Projects"** to see all projects
2. Run **"Get AOP Statistics"** to see comprehensive stats
3. Run **"Get AOP Departments"** to see department list

### Step 7: Test CapEx Proposals
1. Run **"Create CapEx Proposal"** to create a new proposal
2. Copy the returned `id` and set `proposal_id` variable
3. Run **"Get CapEx Proposals"** to see all proposals
4. Run **"Get CapEx Proposal by ID"** to see specific proposal

## 📊 Sample Data

The generated Excel template includes:
- **8 projects** across **5 departments**
- **Total budget**: $835,000
- **Departments**: IT, Finance, Operations, HR, Marketing
- **Project Types**: Infrastructure, Software, Equipment

## 🔧 Troubleshooting

### Common Issues:

1. **"Address already in use"**
   - Kill existing server: `lsof -ti:5001 | xargs kill -9`
   - Restart server: `python3 run_server.py`

2. **"Invalid token"**
   - Get a fresh token using "Get Test Token"
   - Update the `auth_token` variable

3. **"File upload fails"**
   - Ensure file is Excel format (.xlsx or .xls)
   - Check file size (should be reasonable)
   - Verify file has required columns

4. **"Authentication failed"**
   - Verify server is running
   - Check token is valid and not expired
   - Ensure Authorization header is set correctly

### Testing Tips:

1. **Use the generated template**: `aop_template_20250717_003222.xlsx`
2. **Check response status codes**: 200 = success, 4xx = client error, 5xx = server error
3. **Review response bodies**: They contain useful information about operations
4. **Use filters**: Try different department, fiscal year, and status filters

## 📈 Expected Responses

### Successful Upload Response:
```json
{
  "success": true,
  "message": "Successfully uploaded 8 AOP projects",
  "projects": [...],
  "uploaded_at": "2025-07-17T00:32:22.123456"
}
```

### AOP Statistics Response:
```json
{
  "success": true,
  "stats": {
    "total_projects": 8,
    "total_budget": 835000.0,
    "department_breakdown": {...},
    "average_budget": 104375.0
  }
}
```

## 🎯 Next Steps

After testing the API:
1. **Frontend Integration**: Use these endpoints in your React/Next.js frontend
2. **Real Authentication**: Replace test tokens with real user authentication
3. **File Validation**: Add more robust Excel file validation
4. **Error Handling**: Implement comprehensive error handling
5. **Performance**: Add pagination for large datasets

---

**Happy Testing! 🚀** 