#!/usr/bin/env python3
"""
Minimal API test without database dependencies.
"""

from fastapi import FastAPI

app = FastAPI(title="Minimal Test API")

@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.get("/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    print("Starting minimal test server on http://localhost:8001")
    uvicorn.run(app, host="0.0.0.0", port=8001)