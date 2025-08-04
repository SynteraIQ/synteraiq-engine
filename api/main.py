import logging
import os
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

# Import database
from api.db.database import test_db_connection
from api.db.init_db import init_db

# Assistant models
from api.entities.assistants import (
    AOPProject,
    ApprovalRequest,
    ApprovalWorkflow,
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

# Integration models
from api.entities.integrations import Assistant, AssistantType, Conversation, FileUpload

# Assistant routers (top level)
from api.routers.assistants import base_assistant_router

# Import routers
# Core routers
from api.routers.core import accounts_router, auth_router, health_router, public_router

# Integration routers
# Temporarily commented out due to import errors
# from api.routers.integrations import (
#     oauth_router,
#     temporal_capex_router,
#     smart_upload_router
# )

# Domain routers moved to assistants
# Agent routers (top level)
# Temporarily commented out due to file processing service issues
# from api.routers.agents import base_agent_router, capex_agent_router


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

app = FastAPI(title="Synteraiq Engine API")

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
# Temporarily commented out due to import errors
# app.include_router(oauth_router, tags=["OAuth"])
# app.include_router(temporal_capex_router, tags=["Temporal CapEx"])
# app.include_router(smart_upload_router, tags=["Smart Upload"])

# Domain routers
# CapEx functionality now in capex_agent_router and base_assistant_router

# Agent routers (top level - no nesting)
# Temporarily commented out due to file processing service issues
# app.include_router(base_agent_router, tags=["Agents"])
# app.include_router(capex_agent_router, tags=["CapEx Agents"])

# Assistant routers (top level - no nesting)
app.include_router(base_assistant_router, tags=["Assistants"])

# Add legacy autofill_router for backward compatibility (temporarily disabled due to Pydantic v2 issues)
# from assistants.capex.api import autofill_router
# app.include_router(autofill_router.router, prefix="/api/capex", tags=["Legacy CapEx Autofill"])


@app.get("/")
def read_root():
    return {"message": "Synteraiq Engine API is live"}


# Health endpoint moved to core/health.py router
