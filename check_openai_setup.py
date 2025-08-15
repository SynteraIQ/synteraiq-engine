#!/usr/bin/env python3
"""
Check OpenAI setup and configuration.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
env_path = Path(__file__).parent / '.env'
if env_path.exists():
    load_dotenv(env_path)
    print(f"✓ Loaded environment from: {env_path}")
else:
    print(f"⚠ No .env file found at: {env_path}")
    print("  Loading from system environment...")
    load_dotenv()

print("\nOpenAI Configuration Check")
print("=" * 50)

# Check API key
api_key = os.getenv("OPENAI_API_KEY")
if api_key:
    if api_key.startswith("sk-"):
        # Mask the key for security
        masked_key = api_key[:7] + "*" * 20 + api_key[-4:]
        print(f"✓ OPENAI_API_KEY found: {masked_key}")
    else:
        print("⚠ OPENAI_API_KEY found but doesn't start with 'sk-'")
        print("  This might not be a valid OpenAI API key")
else:
    print("✗ OPENAI_API_KEY not found!")
    print("\nTo fix this:")
    print("1. Copy .env.example to .env:")
    print("   cp .env.example .env")
    print("\n2. Edit .env and add your OpenAI API key:")
    print("   OPENAI_API_KEY=sk-your-actual-api-key-here")
    print("\n3. Get your API key from:")
    print("   https://platform.openai.com/api-keys")
    sys.exit(1)

# Check model configuration
model = os.getenv("OPENAI_MODEL", "gpt-4-turbo-preview")
print(f"✓ Model: {model}")

embedding_model = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
print(f"✓ Embedding Model: {embedding_model}")

# Check LLM provider
provider = os.getenv("LLM_PROVIDER", "openai")
print(f"✓ LLM Provider: {provider}")

# Test OpenAI import
print("\nTesting OpenAI library...")
try:
    from openai import AsyncOpenAI
    print("✓ OpenAI library imported successfully")
    
    # Try to create client (won't make API calls)
    client = AsyncOpenAI(api_key=api_key)
    print("✓ OpenAI client created successfully")
    
except ImportError:
    print("✗ OpenAI library not installed!")
    print("  Run: pip install openai")
    sys.exit(1)
except Exception as e:
    print(f"✗ Error creating OpenAI client: {e}")
    sys.exit(1)

print("\n" + "=" * 50)
print("✓ OpenAI setup looks good!")
print("\nYou can now test the CapEx autofill API:")
print("  1. Start the server: task dev")
print("  2. Run the test: python test_capex_autofill.py")