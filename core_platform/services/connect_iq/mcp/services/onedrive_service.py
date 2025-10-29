"""
OneDrive Service - Microsoft OneDrive Integration

Provides file storage operations via Microsoft Graph API:
- List files and folders
- Upload files
- Download files
- Create folders
- Delete files
- Move/copy files
- Share files
"""

from typing import Optional, Dict, Any, List, TYPE_CHECKING
from uuid import UUID
import base64

from core_platform.utils.logging import get_logger

if TYPE_CHECKING:
    from core_platform.services.connect_iq.mcp.mcp_wrapper import MCPWrapper

logger = get_logger(__name__)


class OneDriveService:
    """
    Microsoft OneDrive file storage service.
    
    Provides access to user's OneDrive files via Microsoft Graph API.
    All operations require appropriate Files.* scopes.
    
    Scopes:
    - Files.Read: Read user's files
    - Files.ReadWrite: Full file access
    - Files.ReadWrite.All: Access all files (admin)
    """
    
    def __init__(self, mcp: 'MCPWrapper'):
        """
        Initialize OneDrive service.
        
        Args:
            mcp: MCP Wrapper instance for Graph API calls
        """
        self.mcp = mcp
    
    async def list_files(
        self,
        user_integration_id: UUID,
        path: str = "root",
        top: int = 100,
        skip: int = 0,
        order_by: str = "name"
    ) -> Dict[str, Any]:
        """
        List files and folders in OneDrive.
        
        Args:
            user_integration_id: User integration ID
            path: Path to list (default: "root" for root folder)
            top: Number of items to return (max 1000)
            skip: Number of items to skip (pagination)
            order_by: Sort order (name, lastModifiedDateTime, size)
            
        Returns:
            Dict with files list and pagination info:
            {
                "value": [{"id": "...", "name": "...", ...}],
                "@odata.nextLink": "..." (if more results)
            }
            
        Example:
            >>> files = await onedrive.list_files(
            ...     user_integration_id=uuid,
            ...     path="root",
            ...     top=50
            ... )
            >>> for file in files["value"]:
            ...     print(file["name"])
        """
        # Build endpoint
        if path == "root" or path == "/":
            endpoint = "/me/drive/root/children"
        else:
            # Remove leading slash if present
            path = path.lstrip("/")
            endpoint = f"/me/drive/root:/{path}:/children"
        
        # Build query parameters
        params = {
            "$top": min(top, 1000),
            "$skip": skip,
            "$orderby": order_by,
            "$select": "id,name,size,createdDateTime,lastModifiedDateTime,webUrl,folder,file,@microsoft.graph.downloadUrl"
        }
        
        # Execute Graph API call
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Files.Read"],
            operation="onedrive.list_files",
            params=params
        )
        
        logger.info(
            f"Listed {len(result.get('value', []))} files from '{path}' "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def get_file(
        self,
        user_integration_id: UUID,
        item_id: str
    ) -> Dict[str, Any]:
        """
        Get file metadata.
        
        Args:
            user_integration_id: User integration ID
            item_id: OneDrive item ID
            
        Returns:
            File metadata
        """
        endpoint = f"/me/drive/items/{item_id}"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Files.Read"],
            operation="onedrive.get_file"
        )
        
        return result
    
    async def download_file(
        self,
        user_integration_id: UUID,
        item_id: str
    ) -> Dict[str, Any]:
        """
        Get download URL for a file.
        
        Note: Returns download URL, not file content directly.
        Client should use the URL to download the file.
        
        Args:
            user_integration_id: User integration ID
            item_id: OneDrive item ID
            
        Returns:
            Dict with download URL:
            {
                "download_url": "https://...",
                "expires_at": "..."
            }
        """
        endpoint = f"/me/drive/items/{item_id}"
        
        params = {
            "$select": "id,name,@microsoft.graph.downloadUrl"
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Files.Read"],
            operation="onedrive.download_file",
            params=params
        )
        
        download_url = result.get("@microsoft.graph.downloadUrl")
        
        logger.info(
            f"Generated download URL for file {item_id} "
            f"for integration {user_integration_id}"
        )
        
        return {
            "download_url": download_url,
            "file_id": result.get("id"),
            "file_name": result.get("name")
        }
    
    async def upload_file(
        self,
        user_integration_id: UUID,
        file_name: str,
        file_content: bytes,
        folder_path: str = "root",
        conflict_behavior: str = "rename"
    ) -> Dict[str, Any]:
        """
        Upload a file to OneDrive.
        
        Args:
            user_integration_id: User integration ID
            file_name: Name for the file
            file_content: File content as bytes
            folder_path: Folder path (default: "root")
            conflict_behavior: What to do if file exists (rename, replace, fail)
            
        Returns:
            Uploaded file metadata
            
        Example:
            >>> with open("document.pdf", "rb") as f:
            ...     result = await onedrive.upload_file(
            ...         user_integration_id=uuid,
            ...         file_name="document.pdf",
            ...         file_content=f.read()
            ...     )
        """
        # Build endpoint
        if folder_path == "root" or folder_path == "/":
            endpoint = f"/me/drive/root:/{file_name}:/content"
        else:
            folder_path = folder_path.lstrip("/")
            endpoint = f"/me/drive/root:/{folder_path}/{file_name}:/content"
        
        # Set conflict behavior header
        headers = {
            "@microsoft.graph.conflictBehavior": conflict_behavior
        }
        
        # Execute Graph API call with binary content
        # Note: For files < 4MB, use simple upload
        # For files > 4MB, should use upload session (not implemented yet)
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="PUT",
            endpoint=endpoint,
            required_scopes=["Files.ReadWrite"],
            operation="onedrive.upload_file",
            headers=headers,
            # Note: Graph client needs to handle binary content
            # For now, this is a simplified implementation
        )
        
        logger.info(
            f"Uploaded file '{file_name}' to '{folder_path}' "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def create_folder(
        self,
        user_integration_id: UUID,
        folder_name: str,
        parent_path: str = "root"
    ) -> Dict[str, Any]:
        """
        Create a new folder in OneDrive.
        
        Args:
            user_integration_id: User integration ID
            folder_name: Name for the new folder
            parent_path: Parent folder path (default: "root")
            
        Returns:
            Created folder metadata
        """
        # Build endpoint
        if parent_path == "root" or parent_path == "/":
            endpoint = "/me/drive/root/children"
        else:
            parent_path = parent_path.lstrip("/")
            endpoint = f"/me/drive/root:/{parent_path}:/children"
        
        # Build request payload
        payload = {
            "name": folder_name,
            "folder": {},
            "@microsoft.graph.conflictBehavior": "rename"
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Files.ReadWrite"],
            operation="onedrive.create_folder",
            json_data=payload
        )
        
        logger.info(
            f"Created folder '{folder_name}' in '{parent_path}' "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def delete_file(
        self,
        user_integration_id: UUID,
        item_id: str
    ) -> Dict[str, Any]:
        """
        Delete a file or folder from OneDrive.
        
        Args:
            user_integration_id: User integration ID
            item_id: OneDrive item ID to delete
            
        Returns:
            Empty dict on success
        """
        endpoint = f"/me/drive/items/{item_id}"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="DELETE",
            endpoint=endpoint,
            required_scopes=["Files.ReadWrite"],
            operation="onedrive.delete_file"
        )
        
        logger.info(
            f"Deleted item {item_id} for integration {user_integration_id}"
        )
        
        return result
    
    async def move_file(
        self,
        user_integration_id: UUID,
        item_id: str,
        destination_folder_id: str,
        new_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Move or rename a file/folder.
        
        Args:
            user_integration_id: User integration ID
            item_id: Item ID to move
            destination_folder_id: Destination folder ID
            new_name: Optional new name for the item
            
        Returns:
            Updated item metadata
        """
        endpoint = f"/me/drive/items/{item_id}"
        
        payload = {
            "parentReference": {
                "id": destination_folder_id
            }
        }
        
        if new_name:
            payload["name"] = new_name
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="PATCH",
            endpoint=endpoint,
            required_scopes=["Files.ReadWrite"],
            operation="onedrive.move_file",
            json_data=payload
        )
        
        logger.info(
            f"Moved item {item_id} to folder {destination_folder_id} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def copy_file(
        self,
        user_integration_id: UUID,
        item_id: str,
        destination_folder_id: str,
        new_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Copy a file/folder.
        
        Args:
            user_integration_id: User integration ID
            item_id: Item ID to copy
            destination_folder_id: Destination folder ID
            new_name: Optional new name for the copy
            
        Returns:
            Copy operation status (returns 202 Accepted with monitor URL)
        """
        endpoint = f"/me/drive/items/{item_id}/copy"
        
        payload = {
            "parentReference": {
                "id": destination_folder_id
            }
        }
        
        if new_name:
            payload["name"] = new_name
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Files.ReadWrite"],
            operation="onedrive.copy_file",
            json_data=payload
        )
        
        logger.info(
            f"Initiated copy of item {item_id} to folder {destination_folder_id} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def search_files(
        self,
        user_integration_id: UUID,
        query: str,
        top: int = 25
    ) -> Dict[str, Any]:
        """
        Search files in OneDrive.
        
        Args:
            user_integration_id: User integration ID
            query: Search query
            top: Number of results to return
            
        Returns:
            Search results with files
            
        Example:
            >>> results = await onedrive.search_files(
            ...     user_integration_id=uuid,
            ...     query="presentation"
            ... )
        """
        endpoint = f"/me/drive/root/search(q='{query}')"
        
        params = {
            "$top": min(top, 1000)
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Files.Read"],
            operation="onedrive.search_files",
            params=params
        )
        
        logger.info(
            f"Searched OneDrive with query '{query}' "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def create_share_link(
        self,
        user_integration_id: UUID,
        item_id: str,
        link_type: str = "view",
        scope: str = "anonymous"
    ) -> Dict[str, Any]:
        """
        Create a sharing link for a file.
        
        Args:
            user_integration_id: User integration ID
            item_id: Item ID to share
            link_type: Link type (view, edit, embed)
            scope: Link scope (anonymous, organization)
            
        Returns:
            Sharing link details:
            {
                "link": {"webUrl": "https://..."},
                "id": "...",
                "type": "..."
            }
        """
        endpoint = f"/me/drive/items/{item_id}/createLink"
        
        payload = {
            "type": link_type,
            "scope": scope
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="POST",
            endpoint=endpoint,
            required_scopes=["Files.ReadWrite"],
            operation="onedrive.create_share_link",
            json_data=payload
        )
        
        logger.info(
            f"Created {link_type} share link for item {item_id} "
            f"for integration {user_integration_id}"
        )
        
        return result
    
    async def get_file_permissions(
        self,
        user_integration_id: UUID,
        item_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get sharing permissions for a file.
        
        Args:
            user_integration_id: User integration ID
            item_id: Item ID
            
        Returns:
            List of permissions
        """
        endpoint = f"/me/drive/items/{item_id}/permissions"
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Files.Read"],
            operation="onedrive.get_permissions"
        )
        
        return result.get("value", [])
    
    async def get_recent_files(
        self,
        user_integration_id: UUID,
        top: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Get recently accessed files.
        
        Args:
            user_integration_id: User integration ID
            top: Number of files to return
            
        Returns:
            List of recently accessed files
        """
        endpoint = "/me/drive/recent"
        
        params = {
            "$top": min(top, 1000)
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Files.Read"],
            operation="onedrive.get_recent",
            params=params
        )
        
        return result.get("value", [])
    
    async def get_shared_with_me(
        self,
        user_integration_id: UUID,
        top: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Get files shared with the user.
        
        Args:
            user_integration_id: User integration ID
            top: Number of files to return
            
        Returns:
            List of shared files
        """
        endpoint = "/me/drive/sharedWithMe"
        
        params = {
            "$top": min(top, 1000)
        }
        
        result = await self.mcp.execute_graph_call(
            user_integration_id=user_integration_id,
            method="GET",
            endpoint=endpoint,
            required_scopes=["Files.Read"],
            operation="onedrive.get_shared",
            params=params
        )
        
        return result.get("value", [])

