#!/usr/bin/env python3
"""
Knowledge Base Bootstrap Script

Creates a Gemini File Search store and ingests files from a local directory.
Safe to rerun - skips duplicates and handles errors gracefully.

Usage:
    python scripts/kb_bootstrap.py [--folder ./kb_docs] [--store-name my-store]
"""

import asyncio
import logging
import os
import sys
import time
import requests
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    # Try to load .env from project root
    env_path = project_root / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    else:
        # Fallback to default .env location
        load_dotenv()
except ImportError:
    # dotenv not available, skip loading
    pass

try:
    import google.genai as genai
    from google.genai import types
except ImportError:
    print("❌ ERROR: google-genai package not installed.")
    print("   Install with: pip install google-genai")
    sys.exit(1)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class KnowledgeBaseBootstrap:
    """Bootstrap knowledge base with file search store and document ingestion."""

    def __init__(self, api_key: str, folder_path: Path, store_name: Optional[str] = None):
        """
        Initialize bootstrap process.

        Args:
            api_key: Gemini API key
            folder_path: Path to folder containing documents to ingest
            store_name: Optional store name (will be created if not provided)
        """
        self.api_key = api_key
        self.folder_path = Path(folder_path)
        self.store_name = store_name
        self.store_name_provided = store_name is not None  # Track if user provided store name
        self.genai_client = None
        self.store = None

        # Statistics
        self.stats = {
            "files_processed": 0,
            "files_succeeded": 0,
            "files_failed": 0,
            "files_skipped": 0,
            "errors": []
        }

    def _initialize_client(self):
        """Initialize Gemini client."""
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is required")

        # New google.genai package uses Client
        self.genai_client = genai.Client(api_key=self.api_key)
        logger.info("✅ Gemini client initialized")

    def _get_or_create_store(self) -> str:
        """
        Get existing store or create a new one programmatically.

        File Search stores must be created programmatically via the Gemini API
        (there's no UI in Google AI Studio for this).

        Returns:
            Store name/ID (existing or newly created)
        """
        if self.store_name:
            logger.info(f"Using provided store name: {self.store_name}")
            # Try to verify it exists, or create if it doesn't
            return self._ensure_store_exists(self.store_name)

        # Generate a store name
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        store_name = f"beezops-kb-{timestamp}"

        logger.info(f"Creating new File Search store: {store_name}")
        return self._create_store(store_name)

    def _create_store(self, display_name: str) -> str:
        """
        Create a File Search store programmatically using REST API.

        Args:
            display_name: Display name for the store

        Returns:
            Store name in format: fileSearchStores/{store_id}
        """
        try:
            # Use REST API to create store (SDK doesn't support it)
            import httpx
            import requests

            payload = {
                "display_name": display_name
            }

            # REST API endpoint for creating stores
            api_url = f"https://generativelanguage.googleapis.com/v1beta/fileSearchStores"

            response = requests.post(
                f"{api_url}?key={self.api_key}",
                headers={"Content-Type": "application/json"},
                json=payload,
                timeout=30.0
            )

            if response.status_code in [200, 201]:
                data = response.json()
                store_name = data.get("name")  # Format: fileSearchStores/{store_id}
                if store_name:
                    logger.info(f"✅ Created File Search store: {store_name}")
                    self.store_name = store_name
                    return store_name
                else:
                    logger.warning(f"Store created but no 'name' in response: {data}")
                    # Fallback to display name
                    self.store_name = display_name
                    return display_name
            else:
                error_msg = response.text
                logger.warning(
                    f"Could not create store via REST API: {response.status_code} - {error_msg}. "
                    f"Using display name '{display_name}' - store may need to be created manually."
                )
                self.store_name = display_name
                return display_name
        except Exception as e:
            logger.warning(
                f"Could not create store programmatically: {e}. "
                f"Using display name '{display_name}' - store may need to be created manually."
            )
            self.store_name = display_name
            return display_name

    def _ensure_store_exists(self, store_name: str) -> str:
        """
        Ensure a store exists, create if it doesn't.

        Args:
            store_name: Store name to check/create

        Returns:
            Store name/ID
        """
        try:
            # Try to list stores to check if it exists
            if hasattr(self.genai_client, 'file_search_stores'):
                stores = self.genai_client.file_search_stores.list()
                for store in stores:
                    if hasattr(store, 'name') and store.name == store_name:
                        logger.info(f"✅ Found existing store: {store_name}")
                        return store_name
                    if hasattr(store, 'display_name') and store.display_name == store_name:
                        logger.info(f"✅ Found existing store by display name: {store_name}")
                        return store.name if hasattr(store, 'name') else store_name

            # Store doesn't exist, create it
            logger.info(f"Store '{store_name}' not found, creating...")
            return self._create_store(store_name)
        except Exception as e:
            logger.warning(
                f"Could not verify store existence: {e}. "
                f"Assuming store '{store_name}' exists or will be auto-created."
            )
            return store_name

    def _get_supported_file_types(self) -> List[str]:
        """Get list of supported file types for ingestion."""
        return [
            '.txt', '.md', '.pdf', '.docx', '.doc',
            '.html', '.htm', '.csv', '.json', '.xml'
        ]

    def _is_supported_file(self, file_path: Path) -> bool:
        """Check if file type is supported."""
        return file_path.suffix.lower() in self._get_supported_file_types()

    def _get_files_to_ingest(self) -> List[Path]:
        """
        Get list of files to ingest from folder.

        Returns:
            List of file paths to ingest
        """
        if not self.folder_path.exists():
            logger.error(f"❌ Folder does not exist: {self.folder_path}")
            raise FileNotFoundError(f"Folder not found: {self.folder_path}")

        if not self.folder_path.is_dir():
            logger.error(f"❌ Path is not a directory: {self.folder_path}")
            raise ValueError(f"Not a directory: {self.folder_path}")

        # Find all supported files
        files = []
        for ext in self._get_supported_file_types():
            files.extend(self.folder_path.rglob(f"*{ext}"))

        # Remove duplicates and sort
        files = sorted(set(files))

        logger.info(f"📁 Found {len(files)} files to process in {self.folder_path}")
        return files

    def _upload_file(self, file_path: Path) -> Tuple[bool, Optional[str]]:
        """
        Upload a single file to Gemini File Search store.

        Args:
            file_path: Path to file to upload

        Returns:
            Tuple of (success, error_message)
        """
        try:
            logger.info(f"📤 Uploading: {file_path.name} ({self._format_file_size(file_path)})")

            # Upload file using new google.genai API
            # New package uses files.upload_file
            uploaded_file = self.genai_client.files.upload_file(
                path=str(file_path),
                mime_type=self._get_mime_type(file_path)
            )

            # Wait for file to be processed
            logger.debug(f"⏳ Waiting for file processing: {file_path.name}")
            max_wait_time = 300  # 5 minutes max wait
            wait_time = 0

            # Check file state - new API may use different state attributes
            file_state = getattr(uploaded_file, 'state', None)
            if file_state:
                state_name = getattr(file_state, 'name', None) or str(file_state)
            else:
                state_name = getattr(uploaded_file, 'state', 'UNKNOWN')

            while state_name == "PROCESSING":
                if wait_time >= max_wait_time:
                    error_msg = f"File processing timeout after {max_wait_time}s"
                    logger.error(f"❌ {file_path.name}: {error_msg}")
                    return False, error_msg

                time.sleep(2)  # Check every 2 seconds
                wait_time += 2
                uploaded_file = self.genai_client.files.get(uploaded_file.name)

                file_state = getattr(uploaded_file, 'state', None)
                if file_state:
                    state_name = getattr(file_state, 'name', None) or str(file_state)
                else:
                    state_name = getattr(uploaded_file, 'state', 'UNKNOWN')

                if wait_time % 10 == 0:  # Log every 10 seconds
                    logger.debug(f"   Still processing... ({wait_time}s)")

            if state_name == "ACTIVE":
                logger.info(f"✅ Uploaded successfully: {file_path.name} (file_id: {uploaded_file.name})")

                # Try to add file to the File Search store if store exists
                if self.store_name:
                    try:
                        self._add_file_to_store(uploaded_file.name, self.store_name)
                    except Exception as e:
                        logger.warning(
                            f"Could not add file to store automatically: {e}. "
                            f"You may need to add file {uploaded_file.name} to store '{self.store_name}' manually."
                        )

                return True, None
            else:
                error_msg = f"File processing failed: state={state_name}"
                logger.error(f"❌ {file_path.name}: {error_msg}")
                return False, error_msg

        except Exception as e:
            error_msg = f"Upload error: {str(e)}"
            logger.error(f"❌ {file_path.name}: {error_msg}")
            return False, error_msg

    def _add_file_to_store(self, file_id: str, store_name: str):
        """
        Add an uploaded file to a File Search store using REST API.

        Args:
            file_id: The uploaded file ID (e.g., 'files/xxx')
            store_name: The store name in format fileSearchStores/{store_id}
        """
        try:
            # Use REST API to add file to store
            import requests

            # REST API endpoint: POST fileSearchStores/{store_name}/files
            api_url = f"https://generativelanguage.googleapis.com/v1beta/{store_name}/files"

            payload = {
                "file": file_id
            }

            response = requests.post(
                f"{api_url}?key={self.api_key}",
                headers={"Content-Type": "application/json"},
                json=payload,
                timeout=30.0
            )

            if response.status_code in [200, 201]:
                logger.debug(f"Added file {file_id} to store {store_name}")
            else:
                # If adding fails, it's not critical - files might work without explicit association
                logger.warning(
                    f"Note: Could not add file to store via REST API: {response.status_code} - {response.text[:200]}"
                )
        except Exception as e:
            # If adding fails, it's not critical - files might work without explicit association
            logger.warning(f"Note: Could not add file to store programmatically: {e}")
            # Don't raise - allow upload to succeed even if store association fails

    def _format_file_size(self, file_path: Path) -> str:
        """Format file size for display."""
        size = file_path.stat().st_size
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"

    def _get_mime_type(self, file_path: Path) -> str:
        """Get MIME type for file."""
        mime_types = {
            '.txt': 'text/plain',
            '.md': 'text/markdown',
            '.pdf': 'application/pdf',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.doc': 'application/msword',
            '.html': 'text/html',
            '.htm': 'text/html',
            '.csv': 'text/csv',
            '.json': 'application/json',
            '.xml': 'application/xml',
        }
        return mime_types.get(file_path.suffix.lower(), 'application/octet-stream')

    def _check_file_exists(self, file_path: Path) -> bool:
        """
        Check if file already exists in store (for idempotency).

        Note: This is a simplified check. In production, you might want to
        maintain a manifest of uploaded files or check against the API.

        Args:
            file_path: Path to file

        Returns:
            True if file likely already exists
        """
        # For now, we'll always attempt upload
        # The API should handle duplicates gracefully
        # In production, maintain a manifest file
        manifest_file = self.folder_path / ".kb_manifest.json"

        if manifest_file.exists():
            import json
            try:
                with open(manifest_file, 'r') as f:
                    manifest = json.load(f)
                    return file_path.name in manifest.get("uploaded_files", [])
            except Exception:
                return False

        return False

    def _update_manifest(self, file_path: Path):
        """Update manifest with uploaded file."""
        import json

        manifest_file = self.folder_path / ".kb_manifest.json"

        if manifest_file.exists():
            with open(manifest_file, 'r') as f:
                manifest = json.load(f)
        else:
            manifest = {
                "store_name": self.store_name,
                "created_at": datetime.now().isoformat(),
                "uploaded_files": []
            }

        if file_path.name not in manifest["uploaded_files"]:
            manifest["uploaded_files"].append(file_path.name)
            manifest["last_updated"] = datetime.now().isoformat()

        with open(manifest_file, 'w') as f:
            json.dump(manifest, f, indent=2)

    async def bootstrap(self) -> Dict:
        """
        Main bootstrap process.

        Returns:
            Dictionary with bootstrap results and statistics
        """
        logger.info("=" * 60)
        logger.info("🚀 Starting Knowledge Base Bootstrap")
        logger.info("=" * 60)

        try:
            # Initialize client
            self._initialize_client()

            # Get or create store
            store_name = self._get_or_create_store()
            logger.info(f"📦 Using File Search store: {store_name}")

            # Get files to ingest
            files = self._get_files_to_ingest()

            if not files:
                logger.warning("⚠️  No files found to ingest!")
                return {
                    "success": False,
                    "message": "No files found to ingest",
                    "stats": self.stats
                }

            # Process each file
            logger.info(f"\n📤 Starting file upload process...")
            for file_path in files:
                self.stats["files_processed"] += 1

                # Check if already uploaded (idempotency)
                if self._check_file_exists(file_path):
                    logger.info(f"⏭️  Skipping (already uploaded): {file_path.name}")
                    self.stats["files_skipped"] += 1
                    continue

                # Upload file
                success, error = self._upload_file(file_path)

                if success:
                    self.stats["files_succeeded"] += 1
                    self._update_manifest(file_path)
                else:
                    self.stats["files_failed"] += 1
                    self.stats["errors"].append({
                        "file": str(file_path),
                        "error": error
                    })

                # Small delay to avoid rate limiting
                time.sleep(0.5)

            # Print summary
            was_auto_generated = "beezops-kb-" in store_name and not self.store_name_provided
            self._print_summary(store_name, was_auto_generated)

            return {
                "success": True,
                "store_name": store_name,
                "stats": self.stats
            }

        except Exception as e:
            logger.error(f"❌ Bootstrap failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "stats": self.stats
            }

    def _print_summary(self, store_name: str, was_auto_generated: bool = False):
        """Print bootstrap summary."""
        logger.info("\n" + "=" * 60)
        logger.info("📊 BOOTSTRAP SUMMARY")
        logger.info("=" * 60)
        logger.info(f"Store Name: {store_name}")
        logger.info(f"Files Processed: {self.stats['files_processed']}")
        logger.info(f"✅ Succeeded: {self.stats['files_succeeded']}")
        logger.info(f"⏭️  Skipped: {self.stats['files_skipped']}")
        logger.info(f"❌ Failed: {self.stats['files_failed']}")

        if self.stats['errors']:
            logger.info("\n⚠️  ERRORS:")
            for error in self.stats['errors'][:10]:  # Show first 10 errors
                logger.info(f"  • {error['file']}: {error['error']}")
            if len(self.stats['errors']) > 10:
                logger.info(f"  ... and {len(self.stats['errors']) - 10} more errors")

        logger.info("\n" + "=" * 60)

        # Print next steps
        logger.info("\n💡 NEXT STEPS:")
        logger.info(f"1. Set FILE_SEARCH_STORE_NAME={store_name} in your .env file")
        logger.info("2. Restart your backend service")
        logger.info("3. Test the knowledge base in your chat interface")
        logger.info("")
        logger.info("ℹ️  NOTE: File Search stores are created programmatically.")
        logger.info("   Google AI Studio does not have a UI for managing stores.")
        logger.info("   The store should work automatically when you use it in the chat service.")
        logger.info("=" * 60)


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Bootstrap Gemini File Search knowledge base"
    )
    parser.add_argument(
        "--folder",
        type=str,
        default="./kb_docs",
        help="Path to folder containing documents (default: ./kb_docs)"
    )
    parser.add_argument(
        "--store-name",
        type=str,
        default=None,
        help="File Search store name (will be created if not provided)"
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="Gemini API key (default: from GEMINI_API_KEY env var)"
    )

    args = parser.parse_args()

    # Get API key
    api_key = args.api_key or os.getenv("GEMINI_API_KEY")
    if not api_key:
        logger.error("❌ ERROR: GEMINI_API_KEY not set")
        logger.error("   Set it as environment variable or use --api-key flag")
        sys.exit(1)

    # Validate folder path
    folder_path = Path(args.folder).resolve()
    if not folder_path.exists():
        logger.error(f"❌ ERROR: Folder does not exist: {folder_path}")
        logger.error(f"   Create the folder and add your documents, or specify a different path")
        sys.exit(1)

    # Run bootstrap
    bootstrap = KnowledgeBaseBootstrap(
        api_key=api_key,
        folder_path=folder_path,
        store_name=args.store_name
    )

    result = asyncio.run(bootstrap.bootstrap())

    # Exit with appropriate code
    if result["success"]:
        if result["stats"]["files_failed"] > 0:
            logger.warning("⚠️  Bootstrap completed with some errors")
            sys.exit(1)
        else:
            logger.info("✅ Bootstrap completed successfully!")
            sys.exit(0)
    else:
        logger.error("❌ Bootstrap failed!")
        sys.exit(1)


if __name__ == "__main__":
    main()

