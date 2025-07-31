import os
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv
from datetime import datetime

# Import database
from apps.api.db.database import test_db_connection
from apps.api.db.init_db import init_db

# Import models to ensure they are registered
# import models  # Commented out to avoid conflicts
# Import specific models instead
from apps.api.models.account import Account, AccountSignupRequest, AccountAdmin, AccountInvitation
from apps.api.models.organization import Organization
from apps.api.models.user import User, UserRole
from apps.api.models.capex import AOPProject, CapExProposal, CapExApproval
from apps.api.models.assistant import Assistant, AssistantType
from apps.api.models.approval_workflow import ApprovalWorkflow
from apps.api.models.workflow import WorkflowRequest, WorkflowType, WorkflowStatus
from apps.api.models.user_group import UserGroup
from apps.api.models.conversation import Conversation
from apps.api.models.file_upload import FileUpload
from apps.api.models.enums import *

# Import routers
from apps.api.routers.auth import router as auth_router
from apps.api.routers.accounts import router as accounts_router
from apps.api.routers.public import router as public_router
from apps.api.routers.capex_aop import router as capex_aop_router
from apps.api.routers.capex_intake import router as capex_intake_router
from apps.api.routers.capex_proposals import router as capex_proposals_router
from apps.api.routers.smart_upload import router as smart_upload_router
from apps.api.routers.capex_workflow import router as capex_workflow_router
from apps.api.routers.temporal_capex import router as temporal_capex_router
from apps.api.routers.approvals import router as approvals_router

# Load environment variables
load_dotenv()

# Initialize database
init_db()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('synteraiq_engine.log')
    ]
)

app = FastAPI(title="Synteraiq Engine API")

# Add session middleware
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET_KEY", "your-secret-key-here"),
    session_cookie="synteraiq_session",
    max_age=60 * 60 * 24 * 7  # 1 week
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Include routers
app.include_router(public_router, prefix="/public", tags=["Public"])
app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(accounts_router, prefix="/accounts", tags=["Accounts"])
app.include_router(capex_aop_router, prefix="/capex/aop", tags=["CapEx AOP Projects"])
app.include_router(capex_intake_router, prefix="/capex/intake", tags=["CapEx Intake"])
app.include_router(capex_proposals_router, prefix="/capex/proposals", tags=["CapEx Proposals"])
app.include_router(smart_upload_router, tags=["Smart Upload"])
app.include_router(capex_workflow_router, tags=["CapEx Workflow"])
app.include_router(temporal_capex_router, tags=["Temporal CapEx"])
app.include_router(approvals_router, tags=["Approvals"])

# Add autofill_router to the same app instance
from assistants.capex.api import autofill_router
app.include_router(autofill_router.router, prefix="/api/capex")


@app.get("/")
def read_root():
    return {"message": "Synteraiq Engine API is live"}

@app.get("/health")
def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "message": "Synteraiq Engine API is running",
        "timestamp": datetime.utcnow().isoformat()
    }
