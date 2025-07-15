import os
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv
from datetime import datetime

# Import database
from db.database import test_db_connection
from db.init_db import init_db

# Import models to ensure they are registered
import models

# Import routers
from apps.api.routers.accounts import router as accounts_router
from apps.api.routers.auth import router as auth_router
from apps.api.routers.oauth import router as oauth_router
from apps.api.routers.public import router as public_router
from apps.api.routers.capex_intake import router as capex_intake_router
from apps.api.routers.capex_aop import router as capex_aop_router
from apps.api.routers.capex_proposals import router as capex_proposals_router
from apps.api.routers.capex_approved import router as capex_approved_router
from apps.api.routers.conversation import router as chat_router
# (Add other routers here as needed)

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
app.include_router(oauth_router, prefix="/oauth", tags=["OAuth"])
app.include_router(accounts_router, prefix="/accounts", tags=["Accounts"])
app.include_router(capex_intake_router, tags=["CapEx Intake"])
app.include_router(capex_aop_router, tags=["CapEx AOP Projects"])
app.include_router(capex_proposals_router, tags=["CapEx Proposals"])
app.include_router(capex_approved_router, tags=["CapEx Approved Projects"])
app.include_router(chat_router, tags=["Chat"])
# (Include other routers here)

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