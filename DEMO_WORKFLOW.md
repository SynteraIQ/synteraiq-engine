# Synteraiq Engine Demo Workflow

This document provides a complete demo workflow for the Synteraiq Engine platform, showcasing its key features and capabilities.

## Prerequisites

1. Ensure all services are running:
   ```bash
   # Start Docker services
   docker-compose up -d
   
   # Start the API server
   task api:dev
   
   # Verify services
   task services:status
   ```

2. Initialize demo data:
   ```bash
   ./venv/bin/python init_demo_data.py
   ```

## Demo Workflow

### 1. Authentication & Access Control

The platform supports multiple user roles with different permissions:

- **Admin User**: Full system access
  - Email: `admin@demo.com`
  - Password: `demo123`

- **Manager**: Can create and manage proposals
  - Email: `manager@demo.com`
  - Password: `demo123`

- **Director**: Can approve higher-value proposals
  - Email: `director@demo.com`
  - Password: `demo123`

- **Viewer**: Read-only access
  - Email: `viewer@demo.com`
  - Password: `demo123`

### 2. API Testing

Run the comprehensive API test suite:

```bash
./venv/bin/python test_demo_api.py
```

This will test:
- Authentication endpoints
- Account and organization management
- CapEx proposal CRUD operations
- AI agent execution
- OAuth integration endpoints
- Temporal workflow endpoints
- Smart upload capabilities

### 3. Interactive Demo Flow

#### Step 1: Access the API Documentation

Open your browser and navigate to:
- API Docs: http://localhost:5001/docs
- ReDoc: http://localhost:5001/redoc

#### Step 2: Authenticate via API

Using the Swagger UI at `/docs`:

1. Click on the `/auth/login` endpoint
2. Click "Try it out"
3. Enter credentials:
   ```json
   {
     "email": "admin@demo.com",
     "password": "demo123"
   }
   ```
4. Copy the `access_token` from the response
5. Click "Authorize" button at the top
6. Enter: `Bearer <your-token>`

#### Step 3: Explore Account Structure

1. **Get Current Account**: `/accounts/current`
   - Shows the demo corporation details
   
2. **List Organizations**: `/accounts/{account_id}/organizations`
   - Shows the demo HQ organization

3. **List Users**: `/accounts/{account_id}/users`
   - Shows all demo users and their roles

#### Step 4: Work with CapEx Proposals

1. **List AOP Projects**: `/assistants/capex/aop-projects`
   - View pre-created AOP projects with budgets

2. **List Proposals**: `/assistants/capex/proposals`
   - See existing proposals in various states

3. **Create New Proposal**:
   ```json
   {
     "title": "New Data Center Equipment",
     "description": "Purchase servers and networking equipment for new data center",
     "justification": "Support business expansion into new region",
     "requested_amount": 750000,
     "risk_level": "MEDIUM",
     "estimated_roi": 25.5,
     "payback_period_months": 36
   }
   ```

4. **View Approval Workflow**: `/assistants/capex/proposals/{id}/approvals`
   - See the approval chain and current status

#### Step 5: Use AI Agents

1. **List Available Agents**: `/agents`
   - Shows all registered agents

2. **Execute Cost Estimator**:
   ```json
   {
     "agent_type": "cost_estimator",
     "input_data": {
       "description": "Build a new mobile application with React Native",
       "scope": "iOS and Android apps with backend API"
     }
   }
   ```

3. **Execute ROI Estimator**:
   ```json
   {
     "agent_type": "roi_estimator",
     "input_data": {
       "investment_amount": 500000,
       "expected_annual_savings": 150000,
       "implementation_months": 6
     }
   }
   ```

#### Step 6: Test Smart Upload

1. **Analyze File Schema**: `/smart-upload/analyze`
   ```json
   {
     "filename": "aop_budget_2025.xlsx",
     "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
     "schema_type": "aop_plan"
   }
   ```

2. **Process Upload**: `/smart-upload/process`
   - Would normally accept file upload
   - Validates against schema
   - Extracts and enriches data using AI agents

#### Step 7: Temporal Workflows

1. **Check Workflow Status**: `/temporal/workflows`
   - Shows active approval workflows

2. **Start Approval Workflow**: `/temporal/workflows/start`
   ```json
   {
     "proposal_id": "<proposal-uuid>",
     "workflow_type": "approval"
   }
   ```

### 4. Multi-Agent Orchestration Demo

The platform includes an intelligent agent orchestration system:

1. **Autofill Orchestrator**: Coordinates multiple agents
   - Extracts data from uploaded files
   - Estimates costs using cost_estimator agent
   - Calculates ROI using roi_estimator agent
   - Generates descriptions and justifications
   - Suggests proposal numbers

2. **Agent Execution Flow**:
   ```bash
   # Via API
   POST /agents/capex/autofill
   {
     "file_data": {
       "project_name": "Cloud Migration Phase 2",
       "department": "IT Infrastructure",
       "budget_year": 2025
     }
   }
   ```

### 5. OAuth Integration Demo

The platform supports OAuth with Google and Microsoft:

1. **Initiate OAuth Flow**:
   - Google: `GET /oauth/google?email=user@company.com`
   - Microsoft: `GET /oauth/microsoft?email=user@company.com`

2. **Handle Callback**:
   - Receives authorization code
   - Exchanges for access token
   - Creates/updates user account
   - Returns JWT for API access

### 6. Role-Based Access Demo

Test different user permissions:

1. **As Viewer** (viewer@demo.com):
   - ✅ Can view proposals
   - ✅ Can view approvals
   - ❌ Cannot create proposals
   - ❌ Cannot approve

2. **As Manager** (manager@demo.com):
   - ✅ Can create proposals
   - ✅ Can edit own proposals
   - ✅ Can approve up to $50,000
   - ❌ Cannot approve above limit

3. **As Director** (director@demo.com):
   - ✅ Can approve up to $100,000
   - ✅ Can reassign approvals
   - ✅ Can view all proposals

## Key Features Demonstrated

1. **Multi-Tenant Architecture**
   - Account and organization isolation
   - Role-based access control
   - Configurable approval thresholds

2. **AI-Powered Automation**
   - Intelligent data extraction
   - Cost estimation
   - ROI calculation
   - Content generation

3. **Workflow Management**
   - Temporal-based approval workflows
   - Configurable approval chains
   - Real-time status tracking

4. **Enterprise Integrations**
   - OAuth authentication
   - File upload and processing
   - Schema validation
   - API-first design

5. **Scalable Architecture**
   - Microservices design
   - Message queue integration
   - Horizontal scaling support

## Troubleshooting

1. **Server not starting**:
   ```bash
   # Check if port 5001 is in use
   lsof -i:5001
   
   # Kill existing process
   kill -9 <PID>
   ```

2. **Database connection errors**:
   ```bash
   # Reset database
   task db:reset
   
   # Reinitialize demo data
   ./venv/bin/python init_demo_data.py
   ```

3. **Import errors**:
   ```bash
   # Ensure all dependencies are installed
   ./venv/bin/pip install -r requirements.txt
   ```

## Next Steps

1. **Customize Demo Data**: Modify `init_demo_data.py` to create industry-specific examples

2. **Extend Agents**: Add new agents in the `agents/` directory for specialized tasks

3. **Configure Workflows**: Customize approval workflows in Temporal

4. **Add Integrations**: Connect to real enterprise systems (ERP, CRM, etc.)

5. **Deploy to Production**: Use the Docker setup for containerized deployment

## API Endpoints Summary

### Authentication
- `POST /auth/login` - User login
- `POST /auth/logout` - User logout
- `POST /auth/refresh` - Refresh token

### Accounts & Organizations
- `GET /accounts/current` - Current account info
- `GET /accounts/{id}/organizations` - List organizations
- `GET /accounts/{id}/users` - List users

### CapEx Management
- `GET /assistants/capex/proposals` - List proposals
- `POST /assistants/capex/proposals` - Create proposal
- `GET /assistants/capex/proposals/{id}` - Get proposal
- `PUT /assistants/capex/proposals/{id}` - Update proposal
- `GET /assistants/capex/proposals/{id}/approvals` - Get approvals

### AI Agents
- `GET /agents` - List agents
- `POST /agents/execute` - Execute agent
- `POST /agents/capex/autofill` - Autofill CapEx data

### Integrations
- `GET /oauth/{provider}` - Initiate OAuth
- `POST /smart-upload/analyze` - Analyze file
- `POST /smart-upload/process` - Process upload
- `GET /temporal/workflows` - List workflows

---

This demo showcases the Synteraiq Engine's capability to streamline enterprise CapEx management through intelligent automation, workflow orchestration, and seamless integrations.