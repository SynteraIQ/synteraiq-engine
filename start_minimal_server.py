#!/usr/bin/env python3
"""Minimal server startup to bypass import issues"""
import sys

sys.path.insert(0, ".")

import logging

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Configure logging
logging.basicConfig(level=logging.INFO)

# Create FastAPI app
app = FastAPI(
    title="SynteraIQ Engine API (Minimal)",
    version="1.0.0",
    description="Minimal API server",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {"message": "SynteraIQ Engine API is running (minimal mode)"}


@app.get("/health")
async def health():
    return {"status": "healthy", "mode": "minimal"}


if __name__ == "__main__":
    print("Starting minimal server on http://localhost:5001")
    print("This bypasses modules with syntax errors")
    uvicorn.run(app, host="0.0.0.0", port=5001, log_level="info")
