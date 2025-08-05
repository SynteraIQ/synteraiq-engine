import logging
import os
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder, ENCODERS_BY_TYPE
from starlette.middleware.sessions import SessionMiddleware
from starlette.datastructures import UploadFile as StarletteUploadFile

# Import database
from api.db.database import test_db_connection
from api.db.init_db import init_db

# Assistant models
from api.entities.assistants import (
    AOPProject,
    # ApprovalRequest,  # Deprecated - use core.workflow
    # ApprovalWorkflow,  # Deprecated - use core.workflow
    CapExApproval,
    CapExProposal,
)

# Import models to ensure they are registered
# Core models
from api.entities.core import (
    Account,
    AccountAdmin,
    Organization,
    User,
    UserRoleAssignment,
)
# Workflow models
from api.entities.core.workflow import (
    Workflow,
    Step,
    StepAction,
    WorkflowTemplate,
)

# Integration models
from api.entities.integrations import Assistant, AssistantType, Conversation, FileUpload

# Assistant routers (top level)
from api.routers.assistants import base_assistant_router

# Import routers
# Core routers
from api.routers.core import accounts_router, auth_router, health_router, public_router

# Integration routers
from api.routers.integrations import (
    oauth_router,
    temporal_capex_router,
    smart_upload_router
)

# Domain routers
from api.routers.domains import capex_router

# Domain routers moved to assistants
# Agent routers (top level)
from api.routers.agents import agent_router, base_agent_router, capex_agent_router


# Load environment variables
load_dotenv()

# Initialize database
init_db()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("synteraiq_engine.log")],
)

# Patch the bytes encoder to handle errors gracefully
def safe_bytes_encoder(obj):
    try:
        return obj.decode('utf-8')
    except:
        return "<binary data>"

# Encoder for UploadFile objects
def upload_file_encoder(obj):
    return f"<UploadFile: {obj.filename}>"

# Override the encoders
ENCODERS_BY_TYPE[bytes] = safe_bytes_encoder
ENCODERS_BY_TYPE[StarletteUploadFile] = upload_file_encoder
# Also handle FastAPI's UploadFile
try:
    from fastapi import UploadFile as FastAPIUploadFile
    ENCODERS_BY_TYPE[FastAPIUploadFile] = upload_file_encoder
except:
    pass

app = FastAPI(title="Synteraiq Engine API")


# Custom exception handler for validation errors
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Custom handler for validation errors to properly handle bytes in error messages
    """
    def clean_error_dict(obj):
        """Recursively clean error dictionary to remove non-serializable objects"""
        if isinstance(obj, dict):
            cleaned = {}
            for key, value in obj.items():
                cleaned[key] = clean_error_dict(value)
            return cleaned
        elif isinstance(obj, list):
            return [clean_error_dict(item) for item in obj]
        elif isinstance(obj, bytes):
            return obj.decode('utf-8', errors='replace')
        elif hasattr(obj, 'read') and hasattr(obj, 'filename'):
            # This is likely an UploadFile
            return f"<UploadFile: {getattr(obj, 'filename', 'unknown')}>"
        elif hasattr(obj, '__dict__') and not isinstance(obj, (str, int, float, bool, type(None))):
            # Convert complex objects to string representation
            return str(obj)
        else:
            return obj
    
    try:
        # Get the raw errors
        errors = exc.errors()
        # Clean the errors before encoding
        cleaned_errors = clean_error_dict(errors)
        
        return JSONResponse(
            status_code=422,
            content={"detail": cleaned_errors}
        )
    except Exception as e:
        # Fallback if cleaning fails
        return JSONResponse(
            status_code=422,
            content={"detail": [{"msg": "Validation error occurred", "type": "value_error"}]}
        )


# Add session middleware
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET_KEY", "your-secret-key-here"),
    session_cookie="synteraiq_session",
    max_age=60 * 60 * 24 * 7,  # 1 week
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Core routers
app.include_router(health_router, tags=["Health"])
app.include_router(public_router, prefix="/public", tags=["Public"])
app.include_router(auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(accounts_router, prefix="/accounts", tags=["Accounts"])

# Integration routers
app.include_router(oauth_router, tags=["OAuth"])
app.include_router(temporal_capex_router, tags=["Temporal CapEx"])
app.include_router(smart_upload_router, tags=["Smart Upload"])

# Domain routers
app.include_router(capex_router, tags=["CapEx Domain"])
# CapEx functionality now in capex_agent_router and base_assistant_router

# Agent routers (top level - no nesting)
app.include_router(agent_router, tags=["Agents"])
app.include_router(base_agent_router, tags=["Base Agents"])
app.include_router(capex_agent_router, tags=["CapEx Agents"])

# Assistant routers (top level - no nesting)
app.include_router(base_assistant_router, tags=["Assistants"])

# Add legacy autofill_router for backward compatibility (temporarily disabled due to Pydantic v2 issues)
# from assistants.capex.api import autofill_router
# app.include_router(autofill_router.router, prefix="/api/capex", tags=["Legacy CapEx Autofill"])


@app.get("/")
def read_root():
    return {"message": "Synteraiq Engine API is live"}


# Health endpoint moved to core/health.py router
