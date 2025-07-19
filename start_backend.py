#!/usr/bin/env python3
"""
Script to start the Synteraiq Engine backend server
"""

import sys
import os
import subprocess
import time

def check_imports():
    """Check if all required imports work"""
    print("🔍 Checking imports...")
    
    try:
        # Test basic imports
        from apps.api.utils.pagination import PaginationResponse
        print("✅ Pagination utilities imported successfully")
        
        from apps.api.models.approval_workflow import ApprovalWorkflow
        print("✅ Approval workflow models imported successfully")
        
        # Import services
        from apps.api.services.user_service import UserService
        from apps.api.services.account_service import AccountService
        from apps.api.services.organization_service import OrganizationService
        from apps.api.services.assistant_service import AssistantService
        from apps.api.services.capex_service import CapExService
        from apps.api.services.auth_service import AuthService
        from apps.api.services.smart_upload_service import SmartUploadService
        from apps.api.services.file_upload_service import FileUploadService
        from apps.api.services.upload_metadata_service import UploadMetadataService
        from apps.api.services.chat_service import ChatService
        from apps.api.services.approval_workflow_service import ApprovalWorkflowService
        from apps.api.services.user_group_service import UserGroupService

        print("✅ All services imported successfully")
        
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

def start_server():
    """Start the FastAPI server"""
    print("🚀 Starting Synteraiq Engine backend server...")
    print("📍 Server will be available at: http://localhost:5001")
    print("📚 API documentation at: http://localhost:5001/docs")
    print("🔧 Press Ctrl+C to stop the server")
    print("=" * 60)
    
    try:
        # Start the server using uvicorn
        cmd = [
            sys.executable, "-m", "uvicorn",
            "apps.api.main:app",
            "--host", "0.0.0.0",
            "--port", "5001",
            "--reload"
        ]
        
        subprocess.run(cmd, check=True)
        
    except KeyboardInterrupt:
        print("\n🛑 Server stopped by user")
    except subprocess.CalledProcessError as e:
        print(f"❌ Server failed to start: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False
    
    return True

def main():
    """Main function"""
    print("🎯 Synteraiq Engine Backend Startup")
    print("=" * 50)
    
    # Check if we're in the right directory
    if not os.path.exists("apps/api/main.py"):
        print("❌ Error: Please run this script from the synteraiq-engine directory")
        print("   Current directory:", os.getcwd())
        return False
    
    # Check imports
    if not check_imports():
        print("❌ Import check failed. Please fix the import issues above.")
        return False
    
    print("✅ All imports successful!")
    print()
    
    # Start the server
    return start_server()

if __name__ == "__main__":
    success = main()
    if not success:
        sys.exit(1) 