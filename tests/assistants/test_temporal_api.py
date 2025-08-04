#!/usr/bin/env python3
"""
Test Temporal client connection through the API
"""
import asyncio
import sys
import os

# Add the apps/api directory to path so we can import the service
sys.path.append('apps/api')

from services.temporal_client import TemporalCapExClient

async def test_temporal_api_client():
    """Test the API's Temporal client"""
    print("🔧 Testing FastAPI Temporal Client...")
    
    try:
        # Create client instance (same as used in API)
        client = TemporalCapExClient()
        
        # Test connection
        await client.connect()
        print("✅ Temporal client connected successfully")
        
        # Test that we can get the client info
        print(f"📍 Host: {client.temporal_host}")
        print(f"🏷️  Namespace: {client.namespace}")
        
        # Close client
        await client.close()
        print("✅ Client closed successfully")
        
        return True
        
    except Exception as e:
        print(f"❌ Error testing Temporal client: {e}")
        return False

if __name__ == "__main__":
    success = asyncio.run(test_temporal_api_client())
    if success:
        print("\n🎉 Temporal API client is working correctly!")
        print("The connection error issue should now be resolved.")
    else:
        print("\n💥 Temporal API client still has issues.")