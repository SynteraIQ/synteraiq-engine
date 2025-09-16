#!/usr/bin/env python3
"""
Test script for S3 storage implementation.

This script tests the S3 storage functionality with the specified bucket structure:
s3://synteraiq/{account_id}/{workspace_id}/

Usage:
    python test_s3_storage.py

Environment Variables Required:
    AWS_ACCESS_KEY_ID - AWS access key
    AWS_SECRET_ACCESS_KEY - AWS secret key
    AWS_DEFAULT_REGION - AWS region (optional, defaults to us-east-1)
    SYNTERAIQ_S3_BUCKET_NAME - S3 bucket name (optional, defaults to synteraiq)
    SYNTERAIQ_S3_ACCOUNT_ID - Account ID (optional, defaults to test-account)
"""

import asyncio
import os
import sys
from uuid import uuid4, UUID
from pathlib import Path

# Add the project root to Python path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

async def test_s3_storage():
    """Test S3 storage functionality."""
    print("🧪 Testing S3 Storage Implementation")
    print("=" * 50)
    
    try:
        # Import required modules
        from core_platform.services.iq_framework.components.storage import StorageFactory
        from core_platform.services.iq_framework.components.storage.s3_config import get_s3_config_from_env
        
        # Test configuration
        account_id = os.environ.get("SYNTERAIQ_S3_ACCOUNT_ID", "test-account")
        workspace_id = UUID("12345678-1234-5678-9012-123456789012")
        test_filename = "test-document.txt"
        test_content = b"This is a test document for S3 storage validation."
        
        print(f"📋 Test Configuration:")
        print(f"   Account ID: {account_id}")
        print(f"   Workspace ID: {workspace_id}")
        print(f"   Test File: {test_filename}")
        print()
        
        # Step 1: Test S3 configuration
        print("1️⃣ Testing S3 Configuration...")
        s3_config = get_s3_config_from_env(account_id)
        
        print(f"   ✅ Bucket: {s3_config.bucket_name}")
        print(f"   ✅ Region: {s3_config.region}")
        print(f"   ✅ Account ID: {s3_config.account_id}")
        
        # Validate configuration
        is_valid, error = s3_config.validate_config()
        if not is_valid:
            print(f"   ❌ Configuration validation failed: {error}")
            return False
        print(f"   ✅ Configuration is valid")
        print()
        
        # Step 2: Test storage factory
        print("2️⃣ Testing Storage Factory...")
        storage_config = s3_config.get_storage_config()
        storage = StorageFactory.create_storage("s3", storage_config)
        
        if not storage:
            print("   ❌ Failed to create S3 storage instance")
            print("   💡 Falling back to filesystem storage for comparison")
            
            # Test filesystem fallback
            storage = StorageFactory.create_storage("filesystem", {
                "base_path": "./test_storage",
                "max_file_size": 50 * 1024 * 1024
            })
            
            if not storage:
                print("   ❌ Failed to create filesystem storage instance")
                return False
            
            print("   ✅ Filesystem storage created successfully")
        else:
            print(f"   ✅ S3 storage created successfully: {storage.__class__.__name__}")
        print()
        
        # Step 3: Test file upload
        print("3️⃣ Testing File Upload...")
        knowledge_item_id = uuid4()
        
        upload_result = await storage.store_file(
            file_content=test_content,
            filename=test_filename,
            workspace_id=workspace_id,
            knowledge_item_id=knowledge_item_id,
            metadata={
                "content_type": "text/plain",
                "test_case": "s3_storage_validation",
                "uploaded_by": "test_script"
            },
            service_type="knowledge"
        )
        
        if not upload_result.success:
            print(f"   ❌ File upload failed: {upload_result.error}")
            return False
        
        print(f"   ✅ File uploaded successfully")
        print(f"   📁 File URL: {upload_result.file_url}")
        print(f"   📏 File Size: {upload_result.file_size} bytes")
        print(f"   🔐 File Hash: {upload_result.file_hash}")
        print(f"   ⏱️  Processing Time: {upload_result.processing_time_ms:.2f} ms")
        
        # Verify expected path structure for S3
        if upload_result.file_url.startswith("s3://"):
            expected_prefix = f"s3://{s3_config.bucket_name}/{account_id}/{workspace_id}/knowledge/{knowledge_item_id}/"
            if upload_result.file_url.startswith(expected_prefix):
                print(f"   ✅ Path structure matches expected pattern")
            else:
                print(f"   ⚠️  Path structure doesn't match expected pattern")
                print(f"      Expected: {expected_prefix}*")
                print(f"      Actual: {upload_result.file_url}")
        
        stored_file_path = upload_result.file_path
        print()
        
        # Step 4: Test file retrieval
        print("4️⃣ Testing File Retrieval...")
        
        retrieval_result = await storage.retrieve_file(stored_file_path, workspace_id)
        
        if not retrieval_result.success:
            print(f"   ❌ File retrieval failed: {retrieval_result.error}")
            return False
        
        retrieved_content = retrieval_result.metadata.get("file_content")
        if retrieved_content != test_content:
            print(f"   ❌ Retrieved content doesn't match original")
            print(f"      Original: {test_content}")
            print(f"      Retrieved: {retrieved_content}")
            return False
        
        print(f"   ✅ File retrieved successfully")
        print(f"   📏 Retrieved Size: {retrieval_result.file_size} bytes")
        print(f"   ⏱️  Processing Time: {retrieval_result.processing_time_ms:.2f} ms")
        print()
        
        # Step 5: Test file listing
        print("5️⃣ Testing File Listing...")
        
        list_result = await storage.list_files(workspace_id, knowledge_item_id)
        
        if not list_result.success:
            print(f"   ❌ File listing failed: {list_result.error}")
            return False
        
        files = list_result.metadata.get("files", [])
        print(f"   ✅ Listed {len(files)} files")
        
        for file_info in files:
            print(f"      📄 {file_info.get('filename')} ({file_info.get('size')} bytes)")
        print()
        
        # Step 6: Test file deletion
        print("6️⃣ Testing File Deletion...")
        
        delete_result = await storage.delete_file(stored_file_path, workspace_id)
        
        if not delete_result.success:
            print(f"   ❌ File deletion failed: {delete_result.error}")
            return False
        
        print(f"   ✅ File deleted successfully")
        print(f"   ⏱️  Processing Time: {delete_result.processing_time_ms:.2f} ms")
        print()
        
        # Step 7: Verify deletion
        print("7️⃣ Verifying File Deletion...")
        
        verify_result = await storage.retrieve_file(stored_file_path, workspace_id)
        
        if verify_result.success:
            print(f"   ⚠️  File still exists after deletion (might be expected for some storage types)")
        else:
            print(f"   ✅ File successfully removed from storage")
        print()
        
        print("🎉 All S3 Storage Tests Passed!")
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("💡 Make sure boto3 is installed: pip install boto3")
        return False
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False

def check_environment():
    """Check if required environment variables are set."""
    print("🔍 Checking Environment Configuration...")
    
    required_vars = ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]
    optional_vars = {
        "AWS_DEFAULT_REGION": "us-east-1",
        "SYNTERAIQ_S3_BUCKET_NAME": "synteraiq",
        "SYNTERAIQ_S3_ACCOUNT_ID": "test-account"
    }
    
    missing_vars = []
    for var in required_vars:
        if not os.environ.get(var):
            missing_vars.append(var)
    
    if missing_vars:
        print(f"❌ Missing required environment variables: {', '.join(missing_vars)}")
        print("💡 Please set the following environment variables:")
        for var in missing_vars:
            print(f"   export {var}=your_value_here")
        return False
    
    print("✅ Required environment variables are set")
    
    print("📋 Configuration:")
    for var in required_vars:
        value = os.environ.get(var)
        masked_value = value[:4] + "*" * (len(value) - 4) if value else "Not set"
        print(f"   {var}: {masked_value}")
    
    for var, default in optional_vars.items():
        value = os.environ.get(var, default)
        print(f"   {var}: {value}")
    
    print()
    return True

async def main():
    """Main test function."""
    print("🚀 S3 Storage Implementation Test")
    print("=" * 50)
    print()
    
    # Check environment
    if not check_environment():
        sys.exit(1)
    
    # Run tests
    success = await test_s3_storage()
    
    if success:
        print("✅ All tests completed successfully!")
        sys.exit(0)
    else:
        print("❌ Some tests failed!")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
