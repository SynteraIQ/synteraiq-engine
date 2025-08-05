#!/usr/bin/env python3
"""
Run the API Gateway server.
"""

import sys
import os

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import uvicorn
    
    print("Starting SynteraIQ API Gateway...")
    print("Documentation will be available at: http://localhost:8000/docs")
    print("API will be available at: http://localhost:8000/api/v1")
    
    uvicorn.run(
        "api_gateway.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )