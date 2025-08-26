#!/usr/bin/env python3
"""
Run the API Gateway server.
"""

import sys
import os

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

if __name__ == "__main__":
    import uvicorn
    
    # Set development environment
    os.environ.setdefault("ENVIRONMENT", "development")
    
    print("🚀 Starting SynteraIQ API Gateway...")
    print("📚 Documentation: http://localhost:8000/docs")
    print("🔗 API Base: http://localhost:8000/api/v1")
    print("🔐 Test Login: test@example.com / Test@123")
    print("=" * 60)
    
    uvicorn.run(
        "api_gateway.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )