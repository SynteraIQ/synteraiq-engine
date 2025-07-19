#!/usr/bin/env python3
"""
Minimal test server for Synteraiq Engine API on port 5002
"""

import os
import sys
import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timedelta
import random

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

# Generate realistic project data
def generate_projects():
    projects = [
        {
            "id": "1",
            "name": "Data Center Expansion",
            "description": "Expansion of primary data center infrastructure to support 50% growth",
            "status": "approved",
            "budget": 2500000,
            "spent": 1800000,
            "department": "IT Infrastructure",
            "owner": "John Smith",
            "createdDate": "2024-01-15",
            "lastUpdated": "2024-03-20",
            "priority": "high",
            "teamSize": 8
        },
        {
            "id": "2",
            "name": "Cloud Migration Phase 2",
            "description": "Migration of legacy applications to cloud platform",
            "status": "in_progress",
            "budget": 1200000,
            "spent": 850000,
            "department": "Software Engineering",
            "owner": "Sarah Johnson",
            "createdDate": "2024-02-01",
            "lastUpdated": "2024-03-18",
            "priority": "medium",
            "teamSize": 12
        },
        {
            "id": "3",
            "name": "Security System Upgrade",
            "description": "Implementation of next-generation security infrastructure",
            "status": "pending",
            "budget": 800000,
            "spent": 0,
            "department": "Security",
            "owner": "Mike Chen",
            "createdDate": "2024-03-10",
            "lastUpdated": "2024-03-15",
            "priority": "critical",
            "teamSize": 5
        },
        {
            "id": "4",
            "name": "Office Renovation",
            "description": "Modernization of office spaces and meeting rooms",
            "status": "draft",
            "budget": 500000,
            "spent": 0,
            "department": "Facilities",
            "owner": "Lisa Wang",
            "createdDate": "2024-03-01",
            "lastUpdated": "2024-03-05",
            "priority": "low",
            "teamSize": 3
        },
        {
            "id": "5",
            "name": "AI Platform Development",
            "description": "Development of internal AI platform for process automation",
            "status": "completed",
            "budget": 3000000,
            "spent": 2950000,
            "department": "AI/ML",
            "owner": "David Kim",
            "createdDate": "2023-11-01",
            "lastUpdated": "2024-02-28",
            "priority": "high",
            "teamSize": 15
        },
        {
            "id": "6",
            "name": "Network Infrastructure Upgrade",
            "description": "Upgrade of core network infrastructure for improved performance",
            "status": "in_progress",
            "budget": 1500000,
            "spent": 900000,
            "department": "IT Infrastructure",
            "owner": "Alex Rodriguez",
            "createdDate": "2024-01-20",
            "lastUpdated": "2024-03-10",
            "priority": "high",
            "teamSize": 6
        },
        {
            "id": "7",
            "name": "Mobile App Development",
            "description": "Development of new mobile application for customer engagement",
            "status": "approved",
            "budget": 750000,
            "spent": 0,
            "department": "Software Engineering",
            "owner": "Emily Davis",
            "createdDate": "2024-03-05",
            "lastUpdated": "2024-03-12",
            "priority": "medium",
            "teamSize": 8
        },
        {
            "id": "8",
            "name": "Database Migration",
            "description": "Migration from legacy database to modern cloud database",
            "status": "pending",
            "budget": 600000,
            "spent": 0,
            "department": "Data Engineering",
            "owner": "Robert Wilson",
            "createdDate": "2024-02-15",
            "lastUpdated": "2024-03-08",
            "priority": "high",
            "teamSize": 4
        },
        {
            "id": "9",
            "name": "Customer Portal Enhancement",
            "description": "Enhancement of customer portal with new features",
            "status": "draft",
            "budget": 400000,
            "spent": 0,
            "department": "Product Development",
            "owner": "Jennifer Lee",
            "createdDate": "2024-03-08",
            "lastUpdated": "2024-03-14",
            "priority": "medium",
            "teamSize": 5
        },
        {
            "id": "10",
            "name": "Disaster Recovery Setup",
            "description": "Implementation of comprehensive disaster recovery solution",
            "status": "in_progress",
            "budget": 2000000,
            "spent": 1200000,
            "department": "IT Infrastructure",
            "owner": "Michael Brown",
            "createdDate": "2023-12-01",
            "lastUpdated": "2024-03-01",
            "priority": "critical",
            "teamSize": 10
        }
    ]
    return projects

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
    """Mock projects endpoint with multiple projects"""
    projects = generate_projects()
    return {
        "success": True,
        "data": projects
    }

@app.get("/capex/aop/projects/stats")
def get_project_stats():
    """Mock project stats endpoint"""
    projects = generate_projects()
    
    total_projects = len(projects)
    total_budget = sum(p["budget"] for p in projects)
    total_spent = sum(p["spent"] for p in projects)
    active_projects = len([p for p in projects if p["status"] == "in_progress"])
    completed_projects = len([p for p in projects if p["status"] == "completed"])
    pending_approval = len([p for p in projects if p["status"] == "pending"])
    team_members = sum(p["teamSize"] for p in projects)
    
    return {
        "success": True,
        "data": {
            "totalProjects": total_projects,
            "totalBudget": total_budget,
            "totalSpent": total_spent,
            "activeProjects": active_projects,
            "completedProjects": completed_projects,
            "pendingApproval": pending_approval,
            "teamMembers": team_members
        }
    }

@app.get("/capex/aop/projects/departments")
def get_departments():
    """Get unique departments"""
    projects = generate_projects()
    departments = list(set(p["department"] for p in projects))
    return {
        "success": True,
        "data": sorted(departments)
    }

@app.get("/capex/aop/projects/owners")
def get_owners():
    """Get unique owners"""
    projects = generate_projects()
    owners = list(set(p["owner"] for p in projects))
    return {
        "success": True,
        "data": sorted(owners)
    }

if __name__ == "__main__":
    print("Starting Test Server on port 5002...")
    print("API URL: http://localhost:5002")
    print("Health Check: http://localhost:5002/health")
    print("Projects: http://localhost:5002/capex/aop/projects")
    print("Stats: http://localhost:5002/capex/aop/projects/stats")
    print("Press Ctrl+C to stop the server")
    
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=5002,
        reload=False
    ) 