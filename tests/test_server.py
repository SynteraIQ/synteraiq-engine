#!/usr/bin/env python3
"""
Minimal test server for Synteraiq Engine API
"""

import os
import sys
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime

# Set environment variables
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["JWT_SECRET_KEY"] = "test-secret-key"
os.environ["SESSION_SECRET_KEY"] = "test-session-key"
os.environ["ENVIRONMENT"] = "development"

# Create FastAPI app
app = FastAPI(title="Synteraiq Engine API - Test")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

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

@app.get("/capex/aop/projects")
def get_projects():
    """Mock projects endpoint"""
    return {
        "success": True,
        "data": [
            {
                "id": "1",
                "name": "Test Project 1",
                "description": "Test project description",
                "status": "approved",
                "budget": 100000,
                "spent": 50000,
                "department": "IT",
                "owner": "Test User",
                "createdDate": "2024-01-01",
                "lastUpdated": "2024-01-15",
                "priority": "high",
                "teamSize": 5
            }
        ]
    }

@app.get("/capex/aop/projects/stats")
def get_project_stats():
    """Mock project stats endpoint"""
    return {
        "success": True,
        "data": {
            "totalProjects": 1,
            "totalBudget": 100000,
            "totalSpent": 50000,
            "activeProjects": 1,
            "completedProjects": 0,
            "pendingApproval": 0,
            "teamMembers": 5
        }
    }

if __name__ == "__main__":
    print("Starting Test Server...")
    print("API URL: http://localhost:5001")
    print("Health Check: http://localhost:5001/health")
    print("Projects: http://localhost:5001/capex/aop/projects")
    print("Press Ctrl+C to stop the server")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=5001,
        reload=False
    ) 