"""
Example tools demonstrating various patterns and features.

This file shows different ways to create workflow tools:
- Simple tools
- Tools with validation
- Tools with initialization
- Tools with external integrations
- Tools with complex schemas
"""
from typing import List, Optional
from pydantic import BaseModel, Field, validator
from datetime import datetime
import logging

from flow.tools.base import BaseTool, ToolCategory
from flow.tools.registry import register_tool

logger = logging.getLogger(__name__)


# =============================================================================
# Example 1: Simple Calculation Tool
# =============================================================================

@register_tool("add_numbers")
class AddNumbersTool(BaseTool):
    """Simple tool that adds two numbers."""
    
    name = "add_numbers"
    description = "Add two numbers together"
    category = ToolCategory.TRANSFORMATION
    
    class Input(BaseModel):
        a: float = Field(..., description="First number")
        b: float = Field(..., description="Second number")
        
    class Output(BaseModel):
        result: float = Field(..., description="Sum of the numbers")
        
    async def execute(self, inputs: Input) -> Output:
        return self.Output(result=inputs.a + inputs.b)


# =============================================================================
# Example 2: Tool with Custom Validation
# =============================================================================

@register_tool("validate_email")
class ValidateEmailTool(BaseTool):
    """Tool with custom input validation."""
    
    name = "validate_email"
    description = "Validate and normalize email addresses"
    category = ToolCategory.TRANSFORMATION
    
    class Input(BaseModel):
        email: str = Field(..., description="Email address to validate")
        
        @validator('email')
        def email_must_be_valid(cls, v):
            if '@' not in v:
                raise ValueError('Invalid email format')
            return v.lower().strip()
    
    class Output(BaseModel):
        is_valid: bool
        normalized_email: str
        domain: str
        
    async def execute(self, inputs: Input) -> Output:
        parts = inputs.email.split('@')
        return self.Output(
            is_valid=True,
            normalized_email=inputs.email,
            domain=parts[1] if len(parts) > 1 else ""
        )


# =============================================================================
# Example 3: Tool with Initialization
# =============================================================================

@register_tool("database_query")
class DatabaseQueryTool(BaseTool):
    """Tool that initializes a database connection."""
    
    name = "database_query"
    description = "Execute database queries"
    category = ToolCategory.DATABASE
    
    class Input(BaseModel):
        query: str = Field(..., description="SQL query to execute")
        params: dict = Field(default_factory=dict, description="Query parameters")
        
    class Output(BaseModel):
        rows: List[dict] = Field(..., description="Query results")
        count: int = Field(..., description="Number of rows")
        
    async def initialize(self):
        """Initialize database connection."""
        logger.info("Initializing database connection")
        # In real implementation:
        # self.db_connection = await connect_to_database()
        self.db_connection = None  # Placeholder
        await super().initialize()
    
    async def cleanup(self):
        """Clean up database connection."""
        logger.info("Closing database connection")
        # In real implementation:
        # await self.db_connection.close()
        await super().cleanup()
    
    async def execute(self, inputs: Input) -> Output:
        # Simulate database query
        logger.info(f"Executing query: {inputs.query}")
        
        # In real implementation:
        # results = await self.db_connection.execute(inputs.query, inputs.params)
        results = [{"id": 1, "name": "Example"}]
        
        return self.Output(rows=results, count=len(results))


# =============================================================================
# Example 4: Tool with External Integration
# =============================================================================

@register_tool("send_slack_message")
class SendSlackMessageTool(BaseTool):
    """Tool for sending Slack messages."""
    
    name = "send_slack_message"
    description = "Send message to Slack channel"
    category = ToolCategory.NOTIFICATION
    
    class Config(BaseModel):
        webhook_url: str = Field(..., description="Slack webhook URL")
        default_channel: str = Field(default="#general", description="Default channel")
    
    class Input(BaseModel):
        channel: Optional[str] = Field(None, description="Target channel (optional)")
        message: str = Field(..., description="Message to send")
        username: str = Field(default="Workflow Bot", description="Bot username")
        
    class Output(BaseModel):
        success: bool
        message_id: Optional[str] = None
        timestamp: str
        
    async def execute(self, inputs: Input) -> Output:
        # In real implementation:
        # async with httpx.AsyncClient() as client:
        #     response = await client.post(
        #         self.config.webhook_url,
        #         json={
        #             "channel": inputs.channel or self.config.default_channel,
        #             "text": inputs.message,
        #             "username": inputs.username
        #         }
        #     )
        
        # Simulate sending
        logger.info(f"Sending Slack message to {inputs.channel}")
        
        return self.Output(
            success=True,
            message_id="msg_123456",
            timestamp=datetime.utcnow().isoformat()
        )


# =============================================================================
# Example 5: Tool with Complex Schema
# =============================================================================

class Address(BaseModel):
    """Nested address model."""
    street: str
    city: str
    state: str
    zip_code: str
    country: str = "USA"


class Person(BaseModel):
    """Nested person model."""
    name: str
    email: str
    age: int
    address: Address


@register_tool("create_user_profile")
class CreateUserProfileTool(BaseTool):
    """Tool with complex nested schemas."""
    
    name = "create_user_profile"
    description = "Create a user profile with nested data"
    category = ToolCategory.CUSTOM
    
    class Input(BaseModel):
        person: Person = Field(..., description="Person information")
        preferences: dict = Field(default_factory=dict, description="User preferences")
        
    class Output(BaseModel):
        user_id: str
        created_at: str
        profile_complete: bool
        missing_fields: List[str] = Field(default_factory=list)
        
    async def execute(self, inputs: Input) -> Output:
        # Simulate profile creation
        logger.info(f"Creating profile for {inputs.person.name}")
        
        missing = []
        if not inputs.preferences:
            missing.append("preferences")
        
        return self.Output(
            user_id="user_" + inputs.person.email.split('@')[0],
            created_at=datetime.utcnow().isoformat(),
            profile_complete=len(missing) == 0,
            missing_fields=missing
        )


# =============================================================================
# Example 6: Tool with Error Handling
# =============================================================================

@register_tool("safe_division")
class SafeDivisionTool(BaseTool):
    """Tool with comprehensive error handling."""
    
    name = "safe_division"
    description = "Safely divide two numbers with error handling"
    category = ToolCategory.TRANSFORMATION
    
    class Input(BaseModel):
        numerator: float = Field(..., description="Number to divide")
        denominator: float = Field(..., description="Number to divide by")
        
    class Output(BaseModel):
        result: Optional[float] = Field(None, description="Division result")
        error: Optional[str] = Field(None, description="Error message if failed")
        
    async def validate_inputs(self, inputs: dict) -> Optional[str]:
        """Custom validation."""
        if inputs.get("denominator") == 0:
            return "Cannot divide by zero"
        return None
    
    async def execute(self, inputs: Input) -> Output:
        try:
            result = inputs.numerator / inputs.denominator
            return self.Output(result=result, error=None)
        except ZeroDivisionError:
            return self.Output(result=None, error="Division by zero")
        except Exception as e:
            return self.Output(result=None, error=str(e))


# =============================================================================
# How to Use These Tools
# =============================================================================

async def example_usage():
    """Example of using these tools."""
    from flow.tools.registry import tool_registry
    
    # Use simple tool
    add_tool = tool_registry.get_tool("add_numbers")
    result = await add_tool.run({"a": 5, "b": 3})
    print(f"5 + 3 = {result['result']}")
    
    # Use tool with validation
    email_tool = tool_registry.get_tool("validate_email")
    result = await email_tool.run({"email": "user@example.com"})
    print(f"Email is valid: {result['is_valid']}")
    
    # Use tool with complex schema
    profile_tool = tool_registry.get_tool("create_user_profile")
    result = await profile_tool.run({
        "person": {
            "name": "John Doe",
            "email": "john@example.com",
            "age": 30,
            "address": {
                "street": "123 Main St",
                "city": "Springfield",
                "state": "IL",
                "zip_code": "62701"
            }
        },
        "preferences": {"theme": "dark"}
    })
    print(f"Created user: {result['user_id']}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(example_usage())

