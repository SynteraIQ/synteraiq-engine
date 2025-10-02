"""
Request Parser Dependency

Centralized request parsing for different content types.
Handles JSON, form data, multipart, and file uploads.
"""

from typing import Dict, Any, List, Optional, Union
import json
from io import BytesIO

from fastapi import Request, UploadFile, HTTPException, status, Depends
from pydantic import BaseModel

from api_gateway.utils.security import validate_file_upload
from core_platform.utils.logging import get_logger

logger = get_logger(__name__)


class ParsedRequest:
    """Container for parsed request data."""
    
    def __init__(
        self,
        data: Dict[str, Any],
        files: List[UploadFile] = None,
        raw_body: bytes = None,
        content_type: str = None
    ):
        self.data = data or {}
        self.files = files or []
        self.raw_body = raw_body
        self.content_type = content_type
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get value from parsed data."""
        return self.data.get(key, default)
    
    def __getitem__(self, key: str) -> Any:
        """Dictionary-like access."""
        return self.data[key]
    
    def __contains__(self, key: str) -> bool:
        """Check if key exists."""
        return key in self.data
    
    @property
    def has_files(self) -> bool:
        """Check if request has files."""
        return len(self.files) > 0


class RequestParser:
    """
    Centralized request parsing for all content types.
    
    Features:
    - Auto-detect content type
    - Parse JSON, form data, multipart
    - Extract and validate files
    - Consistent error handling
    
    Usage:
        @router.post("/endpoint")
        async def endpoint(
            parsed: ParsedRequest = Depends(RequestParser())
        ):
            data = parsed.data
            files = parsed.files
            # Use parsed data and files
    """
    
    def __init__(
        self,
        validate_files: bool = True,
        max_file_size: Optional[int] = None,
        allowed_extensions: Optional[set] = None
    ):
        self.validate_files = validate_files
        self.max_file_size = max_file_size
        self.allowed_extensions = allowed_extensions
    
    async def __call__(self, request: Request) -> ParsedRequest:
        """Parse request based on content type."""
        content_type = request.headers.get("content-type", "").lower()
        
        logger.debug(
            f"Parsing request with content-type: {content_type}",
            extra={"path": request.url.path, "method": request.method}
        )
        
        if "application/json" in content_type:
            return await self._parse_json(request)
        elif "multipart/form-data" in content_type:
            return await self._parse_multipart(request)
        elif "application/x-www-form-urlencoded" in content_type:
            return await self._parse_form(request)
        else:
            # Default to JSON parsing
            return await self._parse_json(request)
    
    async def _parse_json(self, request: Request) -> ParsedRequest:
        """Parse JSON request body."""
        try:
            body = await request.body()
            
            if not body:
                return ParsedRequest(data={}, raw_body=body, content_type="application/json")
            
            data = json.loads(body)
            
            if not isinstance(data, dict):
                # If it's a list or primitive, wrap it
                data = {"data": data}
            
            return ParsedRequest(
                data=data,
                raw_body=body,
                content_type="application/json"
            )
            
        except json.JSONDecodeError as e:
            logger.warning(f"Invalid JSON in request: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": f"Invalid JSON: {str(e)}",
                    "code": "INVALID_JSON",
                    "position": e.pos if hasattr(e, 'pos') else None
                }
            )
        except Exception as e:
            logger.error(f"Error parsing JSON request: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Failed to parse request body",
                    "code": "PARSE_ERROR"
                }
            )
    
    async def _parse_multipart(self, request: Request) -> ParsedRequest:
        """Parse multipart form data with files."""
        try:
            form = await request.form()
            data = {}
            files = []
            
            for field_name, field_value in form.items():
                if hasattr(field_value, "read"):
                    # It's a file
                    if self.validate_files:
                        validated_file = await validate_file_upload(
                            field_value,
                            allowed_extensions=self.allowed_extensions,
                            max_size=self.max_file_size,
                            required=False
                        )
                        if validated_file:
                            files.append(validated_file)
                            logger.info(f"File uploaded: {validated_file.filename}")
                    else:
                        files.append(field_value)
                else:
                    # Regular form field
                    # Try to parse as JSON if it looks like JSON
                    str_value = str(field_value)
                    if str_value.startswith('{') or str_value.startswith('['):
                        try:
                            data[field_name] = json.loads(str_value)
                        except json.JSONDecodeError:
                            data[field_name] = str_value
                    else:
                        data[field_name] = str_value
            
            # Special handling for 'data' field containing JSON
            if 'data' in data and isinstance(data['data'], str):
                try:
                    parsed_data = json.loads(data['data'])
                    if isinstance(parsed_data, dict):
                        # Merge with other fields
                        data.update(parsed_data)
                        del data['data']
                except json.JSONDecodeError:
                    pass  # Keep as string
            
            return ParsedRequest(
                data=data,
                files=files,
                content_type="multipart/form-data"
            )
            
        except Exception as e:
            logger.error(f"Error parsing multipart request: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Failed to parse multipart data",
                    "code": "PARSE_ERROR"
                }
            )
    
    async def _parse_form(self, request: Request) -> ParsedRequest:
        """Parse URL-encoded form data."""
        try:
            form = await request.form()
            data = {}
            
            for field_name, field_value in form.items():
                # Convert to appropriate type
                str_value = str(field_value)
                
                # Try to parse as JSON if it looks like JSON
                if str_value.startswith('{') or str_value.startswith('['):
                    try:
                        data[field_name] = json.loads(str_value)
                    except json.JSONDecodeError:
                        data[field_name] = str_value
                # Try to parse as number
                elif str_value.isdigit():
                    data[field_name] = int(str_value)
                elif str_value.replace('.', '', 1).isdigit():
                    data[field_name] = float(str_value)
                # Parse boolean
                elif str_value.lower() in ('true', 'false'):
                    data[field_name] = str_value.lower() == 'true'
                else:
                    data[field_name] = str_value
            
            return ParsedRequest(
                data=data,
                content_type="application/x-www-form-urlencoded"
            )
            
        except Exception as e:
            logger.error(f"Error parsing form request: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Failed to parse form data",
                    "code": "PARSE_ERROR"
                }
            )


class JsonParser:
    """Specialized parser for JSON-only endpoints."""
    
    async def __call__(self, request: Request) -> Dict[str, Any]:
        """Parse JSON request body."""
        parser = RequestParser(validate_files=False)
        parsed = await parser._parse_json(request)
        return parsed.data


class FileParser:
    """Specialized parser for file upload endpoints."""
    
    def __init__(
        self,
        max_files: int = 10,
        required: bool = False,
        **validation_kwargs
    ):
        self.max_files = max_files
        self.required = required
        self.validation_kwargs = validation_kwargs
    
    async def __call__(self, request: Request) -> List[UploadFile]:
        """Extract and validate files from request."""
        parser = RequestParser(**self.validation_kwargs)
        parsed = await parser(request)
        
        if self.required and not parsed.files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "At least one file is required",
                    "code": "FILE_REQUIRED"
                }
            )
        
        if len(parsed.files) > self.max_files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": f"Maximum {self.max_files} files allowed",
                    "code": "TOO_MANY_FILES",
                    "max_files": self.max_files
                }
            )
        
        return parsed.files


class PydanticParser:
    """Parser that validates against a Pydantic model."""
    
    def __init__(self, model: type[BaseModel]):
        self.model = model
    
    async def __call__(self, request: Request) -> BaseModel:
        """Parse and validate request against Pydantic model."""
        parser = RequestParser(validate_files=False)
        parsed = await parser(request)
        
        try:
            return self.model(**parsed.data)
        except ValidationError as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Validation failed",
                    "code": "VALIDATION_ERROR",
                    "errors": e.errors()
                }
            )


# Convenience functions for dependency injection

def parse_request(
    validate_files: bool = True,
    **kwargs
) -> RequestParser:
    """Get a request parser with options."""
    return RequestParser(validate_files=validate_files, **kwargs)


def parse_json() -> JsonParser:
    """Get a JSON-only parser."""
    return JsonParser()


def parse_files(required: bool = False, **kwargs) -> FileParser:
    """Get a file parser."""
    return FileParser(required=required, **kwargs)


def parse_with_model(model: type[BaseModel]) -> PydanticParser:
    """Get a parser with Pydantic validation."""
    return PydanticParser(model)