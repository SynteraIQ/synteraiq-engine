#!/usr/bin/env python3
"""
Test script for OAuth configuration and endpoints
"""

import os
import sys
import asyncio
from dotenv import load_dotenv

# Add the apps/api directory to the path
sys.path.append(os.path.join(os.path.dirname(__file__), 'apps', 'api'))

# Load environment variables
load_dotenv()

def test_oauth_config():
    """Test OAuth configuration"""
    print("🔧 Testing OAuth Configuration...")
    
    try:
        from apps.api.config.oauth import validate_oauth_config, get_oauth_config
        
        # Test Google OAuth config
        print("\n📧 Testing Google OAuth configuration...")
        missing_google = validate_oauth_config("google")
        if missing_google:
            print(f"❌ Missing Google OAuth config: {missing_google}")
        else:
            print("✅ Google OAuth configuration is complete")
            google_config = get_oauth_config("google")
            print(f"   - Client ID: {'✅ Set' if google_config['client_id'] else '❌ Missing'}")
            print(f"   - Client Secret: {'✅ Set' if google_config['client_secret'] else '❌ Missing'}")
            print(f"   - Redirect URI: {google_config['redirect_uri']}")
        
        # Test Microsoft OAuth config
        print("\n📧 Testing Microsoft OAuth configuration...")
        missing_microsoft = validate_oauth_config("microsoft")
        if missing_microsoft:
            print(f"❌ Missing Microsoft OAuth config: {missing_microsoft}")
        else:
            print("✅ Microsoft OAuth configuration is complete")
            microsoft_config = get_oauth_config("microsoft")
            print(f"   - Client ID: {'✅ Set' if microsoft_config['client_id'] else '❌ Missing'}")
            print(f"   - Client Secret: {'✅ Set' if microsoft_config['client_secret'] else '❌ Missing'}")
            print(f"   - Redirect URI: {microsoft_config['redirect_uri']}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error testing OAuth config: {e}")
        return False

def test_oauth_service():
    """Test OAuth service"""
    print("\n🔧 Testing OAuth Service...")
    
    try:
        from apps.api.services.oauth_service import oauth_service
        
        # Test state generation
        state = oauth_service.generate_state()
        print(f"✅ State generation: {state[:10]}...")
        
        # Test state validation
        is_valid = oauth_service.validate_state(state, state)
        print(f"✅ State validation: {is_valid}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error testing OAuth service: {e}")
        return False

def test_jwt_utils():
    """Test JWT utilities"""
    print("\n🔧 Testing JWT Utilities...")
    
    try:
        from apps.api.utils.jwt import create_jwt_token, decode_jwt_token, verify_jwt_token
        
        # Test token creation
        payload = {"user_id": "test", "email": "test@example.com"}
        token = create_jwt_token(payload)
        print(f"✅ Token creation: {token[:20]}...")
        
        # Test token decoding
        decoded = decode_jwt_token(token)
        print(f"✅ Token decoding: {decoded['user_id']}")
        
        # Test token verification
        is_valid = verify_jwt_token(token)
        print(f"✅ Token verification: {is_valid}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error testing JWT utils: {e}")
        return False

def test_environment_variables():
    """Test environment variables"""
    print("\n🔧 Testing Environment Variables...")
    
    required_vars = [
        "JWT_SECRET_KEY",
        "SESSION_SECRET_KEY",
        "OAUTH_CALLBACK_URL"
    ]
    
    optional_vars = [
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "MICROSOFT_CLIENT_ID",
        "MICROSOFT_CLIENT_SECRET"
    ]
    
    all_good = True
    
    for var in required_vars:
        value = os.getenv(var)
        if value:
            print(f"✅ {var}: Set")
        else:
            print(f"❌ {var}: Missing (required)")
            all_good = False
    
    print("\nOptional OAuth variables:")
    for var in optional_vars:
        value = os.getenv(var)
        if value:
            print(f"✅ {var}: Set")
        else:
            print(f"⚠️  {var}: Missing (optional for OAuth)")
    
    return all_good

def main():
    """Main test function"""
    print("🚀 OAuth Configuration Test")
    print("=" * 50)
    
    # Test environment variables
    env_ok = test_environment_variables()
    
    # Test OAuth configuration
    config_ok = test_oauth_config()
    
    # Test OAuth service
    service_ok = test_oauth_service()
    
    # Test JWT utilities
    jwt_ok = test_jwt_utils()
    
    # Summary
    print("\n" + "=" * 50)
    print("📊 Test Summary:")
    print(f"   Environment Variables: {'✅ PASS' if env_ok else '❌ FAIL'}")
    print(f"   OAuth Configuration: {'✅ PASS' if config_ok else '❌ FAIL'}")
    print(f"   OAuth Service: {'✅ PASS' if service_ok else '❌ FAIL'}")
    print(f"   JWT Utilities: {'✅ PASS' if jwt_ok else '❌ FAIL'}")
    
    if all([env_ok, config_ok, service_ok, jwt_ok]):
        print("\n🎉 All tests passed! OAuth is ready to use.")
        print("\n📝 Next steps:")
        print("   1. Set up Google OAuth credentials")
        print("   2. Set up Microsoft OAuth credentials")
        print("   3. Test the OAuth flow")
    else:
        print("\n⚠️  Some tests failed. Please check the configuration.")
        print("\n📝 To fix:")
        print("   1. Copy env.example to .env")
        print("   2. Set required environment variables")
        print("   3. Install missing dependencies")

if __name__ == "__main__":
    main() 