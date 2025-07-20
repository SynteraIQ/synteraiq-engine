#!/usr/bin/env python3
"""
Script to run the Temporal worker for CapEx approval workflows
"""

import asyncio
import sys
import os

# Add the apps directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'apps'))

from apps.worker.worker import main

if __name__ == "__main__":
    print("🚀 Starting CapEx Approval Workflow Worker...")
    print("📋 Make sure Temporal server is running on localhost:7233")
    print("🔗 Temporal Web UI: http://localhost:8233")
    print("⏹️  Press Ctrl+C to stop the worker")
    print("-" * 50)
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Worker stopped by user")
    except Exception as e:
        print(f"❌ Worker failed: {e}")
        sys.exit(1) 