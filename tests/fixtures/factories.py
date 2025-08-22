"""
Test data factories for generating test data.
"""

from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from uuid import uuid4
import random
import string
from faker import Faker

fake = Faker()


class AccountFactory:
    """Factory for generating account test data."""
    
    @staticmethod
    def create(**overrides) -> Dict[str, Any]:
        """
        Create account data with optional overrides.
        
        Args:
            **overrides: Fields to override
            
        Returns:
            Account data dictionary
        """
        base_data = {
            "name": fake.company(),
            "slug": fake.slug(),
            "display_name": fake.company(),
            "description": fake.text(max_nb_chars=200),
            "type": random.choice(["BUSINESS", "ENTERPRISE", "DEMO"]),
            "status": "ACTIVE",
            "primary_email": fake.company_email(),
            "primary_phone": fake.phone_number(),
            "country": random.choice(["IND", "USA", "GBR"]),
            "currency": random.choice(["INR", "USD", "GBP"]),
            "timezone": random.choice(["Asia/Kolkata", "America/New_York", "Europe/London"]),
            "language": random.choice(["en-IN", "en-US", "en-GB"]),
            "subscription_tier": random.choice(["trial", "starter", "professional", "enterprise"]),
            "max_workspaces": random.randint(5, 50),
            "max_users": random.randint(10, 500)
        }
        
        # Apply overrides
        base_data.update(overrides)
        
        # Ensure slug is valid
        if "slug" in base_data:
            base_data["slug"] = base_data["slug"].lower().replace(" ", "-")
        
        return base_data
    
    @staticmethod
    def create_many(count: int = 3, **overrides) -> list:
        """Create multiple accounts."""
        return [AccountFactory.create(**overrides) for _ in range(count)]


class UserFactory:
    """Factory for generating user test data."""
    
    @staticmethod
    def create(**overrides) -> Dict[str, Any]:
        """Create user data with optional overrides."""
        base_data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "display_name": fake.name(),
            "password": f"Test@{fake.password(length=8, special_chars=True, digits=True)}",
            "status": "ACTIVE",
            "email_verified": True
        }
        
        base_data.update(overrides)
        return base_data
    
    @staticmethod
    def create_many(count: int = 3, **overrides) -> list:
        """Create multiple users."""
        return [UserFactory.create(**overrides) for _ in range(count)]


class WorkspaceFactory:
    """Factory for generating workspace test data."""
    
    @staticmethod
    def create(account_id: Optional[str] = None, **overrides) -> Dict[str, Any]:
        """Create workspace data with optional overrides."""
        department = random.choice(["Engineering", "Sales", "Marketing", "Finance", "HR"])
        
        base_data = {
            "account_id": account_id or str(uuid4()),
            "name": f"{department} Team",
            "slug": department.lower(),
            "description": fake.text(max_nb_chars=200),
            "is_default": False
        }
        
        base_data.update(overrides)
        return base_data


class CapExProposalFactory:
    """Factory for generating CapEx proposal test data."""
    
    @staticmethod
    def create(**overrides) -> Dict[str, Any]:
        """Create CapEx proposal data with optional overrides."""
        year = datetime.now().year
        number = random.randint(1, 999)
        
        base_data = {
            "proposal_no": f"CAPEX-{year}-{number:03d}",
            "title": fake.catch_phrase(),
            "description": fake.text(max_nb_chars=500),
            "justification": fake.text(max_nb_chars=300),
            "department": random.choice(["IT", "Finance", "Operations", "Sales", "Marketing"]),
            "category": random.choice(["INFRASTRUCTURE", "SOFTWARE", "EQUIPMENT", "FACILITIES"]),
            "priority": random.choice(["LOW", "MEDIUM", "HIGH", "CRITICAL"]),
            "budget_amount": round(random.uniform(10000, 1000000), 2),
            "currency": "INR",
            "estimated_roi": round(random.uniform(5, 50), 1),
            "payback_period_months": random.randint(6, 36),
            "start_date": fake.future_date(end_date="+30d").isoformat(),
            "end_date": fake.future_date(end_date="+365d").isoformat()
        }
        
        base_data.update(overrides)
        return base_data


class WorkflowFactory:
    """Factory for generating workflow test data."""
    
    @staticmethod
    def create(**overrides) -> Dict[str, Any]:
        """Create workflow data with optional overrides."""
        base_data = {
            "name": f"{fake.word().capitalize()} Approval Workflow",
            "description": fake.text(max_nb_chars=200),
            "type": random.choice(["SEQUENTIAL", "PARALLEL", "CONDITIONAL"]),
            "status": "ACTIVE",
            "steps": [
                {
                    "name": "Manager Approval",
                    "type": "APPROVAL",
                    "order": 1,
                    "required": True
                },
                {
                    "name": "Finance Review",
                    "type": "REVIEW",
                    "order": 2,
                    "required": True
                },
                {
                    "name": "Final Approval",
                    "type": "APPROVAL",
                    "order": 3,
                    "required": True
                }
            ]
        }
        
        base_data.update(overrides)
        return base_data


class NotificationFactory:
    """Factory for generating notification test data."""
    
    @staticmethod
    def create(**overrides) -> Dict[str, Any]:
        """Create notification data with optional overrides."""
        base_data = {
            "type": random.choice(["info", "success", "warning", "error"]),
            "category": random.choice(["account", "workspace", "workflow", "system"]),
            "priority": random.choice(["low", "normal", "high", "urgent"]),
            "title": fake.sentence(nb_words=5),
            "message": fake.text(max_nb_chars=200),
            "channels": ["in_app", "email"]
        }
        
        base_data.update(overrides)
        return base_data


class FileUploadFactory:
    """Factory for generating file upload test data."""
    
    @staticmethod
    def create(**overrides) -> Dict[str, Any]:
        """Create file upload data with optional overrides."""
        extension = random.choice([".pdf", ".xlsx", ".docx", ".png", ".jpg"])
        
        base_data = {
            "filename": f"{fake.word()}{extension}",
            "size_bytes": random.randint(1000, 10000000),
            "mime_type": {
                ".pdf": "application/pdf",
                ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ".png": "image/png",
                ".jpg": "image/jpeg"
            }[extension],
            "tags": [fake.word() for _ in range(random.randint(1, 3))]
        }
        
        base_data.update(overrides)
        return base_data


def generate_test_token(user_id: str = None, expires_in: int = 3600) -> str:
    """
    Generate a test JWT token.
    
    Args:
        user_id: User ID for the token
        expires_in: Token expiration in seconds
        
    Returns:
        JWT token string
    """
    # This would be replaced with actual JWT generation in real tests
    return f"test_token_{user_id or uuid4()}_{expires_in}"


def generate_random_string(length: int = 10, chars: str = None) -> str:
    """
    Generate a random string.
    
    Args:
        length: Length of the string
        chars: Characters to use (default: alphanumeric)
        
    Returns:
        Random string
    """
    if chars is None:
        chars = string.ascii_letters + string.digits
    
    return ''.join(random.choice(chars) for _ in range(length))