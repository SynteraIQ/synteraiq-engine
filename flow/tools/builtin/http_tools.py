"""
HTTP and API integration tools.

Tools for making HTTP requests, calling APIs, and handling webhooks.
"""
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field, HttpUrl
import httpx

from flow.tools.base import BaseTool, ToolCategory
from flow.tools.registry import register_tool

logger = logging.getLogger(__name__)


@register_tool("http_request")
class HttpRequestTool(BaseTool):
    """
    Make HTTP requests to external APIs.
    
    Supports GET, POST, PUT, DELETE, PATCH methods with headers,
    query parameters, and request bodies.
    """
    
    name = "http_request"
    description = "Make HTTP requests to external APIs"
    category = ToolCategory.HTTP
    
    class Input(BaseModel):
        url: str = Field(..., description="The URL to request")
        method: str = Field(default="GET", description="HTTP method (GET, POST, PUT, DELETE, PATCH)")
        headers: Dict[str, str] = Field(default_factory=dict, description="HTTP headers")
        params: Dict[str, Any] = Field(default_factory=dict, description="Query parameters")
        json_body: Optional[Dict[str, Any]] = Field(default=None, description="JSON request body")
        timeout: int = Field(default=30, description="Request timeout in seconds")
        
        class Config:
            json_schema_extra = {
                "examples": [
                    {
                        "url": "https://api.example.com/data",
                        "method": "GET",
                        "headers": {"Authorization": "Bearer token123"}
                    }
                ]
            }
    
    class Output(BaseModel):
        status_code: int = Field(..., description="HTTP status code")
        headers: Dict[str, str] = Field(..., description="Response headers")
        body: str = Field(..., description="Response body as string")
        json_data: Optional[Dict[str, Any]] = Field(default=None, description="Parsed JSON response (if applicable)")
        success: bool = Field(..., description="Whether request was successful (2xx status)")
        
    async def execute(self, inputs: Input) -> Output:
        """Execute HTTP request."""
        async with httpx.AsyncClient(timeout=inputs.timeout) as client:
            try:
                response = await client.request(
                    method=inputs.method,
                    url=inputs.url,
                    headers=inputs.headers,
                    params=inputs.params,
                    json=inputs.json_body
                )
                
                # Try to parse JSON response
                json_data = None
                try:
                    json_data = response.json()
                except Exception:
                    pass
                
                return self.Output(
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    body=response.text,
                    json_data=json_data,
                    success=200 <= response.status_code < 300
                )
                
            except httpx.TimeoutException as e:
                self.logger.error(f"Request timeout: {e}")
                raise Exception(f"Request to {inputs.url} timed out after {inputs.timeout}s")
            except Exception as e:
                self.logger.error(f"HTTP request failed: {e}")
                raise


@register_tool("webhook_call")
class WebhookCallTool(BaseTool):
    """
    Send data to a webhook endpoint.
    
    Simplified HTTP POST tool specifically for webhook integrations.
    """
    
    name = "webhook_call"
    description = "Send data to a webhook endpoint"
    category = ToolCategory.HTTP
    
    class Input(BaseModel):
        webhook_url: str = Field(..., description="The webhook URL")
        payload: Dict[str, Any] = Field(..., description="Data to send to webhook")
        headers: Dict[str, str] = Field(default_factory=dict, description="Additional headers")
        secret: Optional[str] = Field(default=None, description="Webhook secret for authentication")
        
    class Output(BaseModel):
        success: bool = Field(..., description="Whether webhook call succeeded")
        status_code: int = Field(..., description="HTTP status code")
        response: str = Field(..., description="Response from webhook")
        
    async def execute(self, inputs: Input) -> Output:
        """Send webhook."""
        headers = {**inputs.headers}
        if inputs.secret:
            headers["X-Webhook-Secret"] = inputs.secret
        
        async with httpx.AsyncClient(timeout=30) as client:
            try:
                response = await client.post(
                    inputs.webhook_url,
                    json=inputs.payload,
                    headers=headers
                )
                
                return self.Output(
                    success=200 <= response.status_code < 300,
                    status_code=response.status_code,
                    response=response.text
                )
                
            except Exception as e:
                self.logger.error(f"Webhook call failed: {e}")
                return self.Output(
                    success=False,
                    status_code=0,
                    response=str(e)
                )

