"""
Test data generators for creating realistic test data.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from uuid import uuid4
import random
import string
from faker import Faker

fake = Faker()


def generate_test_data(
    entity_type: str,
    count: int = 1,
    **overrides
) -> List[Dict[str, Any]]:
    """
    Generate test data for any entity type.
    
    Args:
        entity_type: Type of entity to generate
        count: Number of entities to generate
        **overrides: Field overrides
        
    Returns:
        List of generated entities
    """
    generators = {
        "account": generate_account,
        "user": generate_user,
        "workspace": generate_workspace,
        "capex_proposal": generate_capex_proposal,
        "workflow": generate_workflow,
        "notification": generate_notification,
        "file": generate_file,
    }
    
    generator = generators.get(entity_type)
    if not generator:
        raise ValueError(f"Unknown entity type: {entity_type}")
    
    return [generator(**overrides) for _ in range(count)]


def generate_account(**overrides) -> Dict[str, Any]:
    """Generate account test data."""
    data = {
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
    data.update(overrides)
    return data


def generate_user(**overrides) -> Dict[str, Any]:
    """Generate user test data."""
    data = {
        "email": fake.email(),
        "first_name": fake.first_name(),
        "last_name": fake.last_name(),
        "display_name": fake.name(),
        "password": f"Test@{fake.password(length=8, special_chars=True, digits=True)}",
        "status": "ACTIVE",
        "email_verified": True
    }
    data.update(overrides)
    return data


def generate_workspace(**overrides) -> Dict[str, Any]:
    """Generate workspace test data."""
    department = random.choice(["Engineering", "Sales", "Marketing", "Finance", "HR"])
    data = {
        "name": f"{department} Team",
        "slug": department.lower(),
        "description": fake.text(max_nb_chars=200),
        "is_default": False
    }
    data.update(overrides)
    return data


def generate_capex_proposal(**overrides) -> Dict[str, Any]:
    """Generate CapEx proposal test data."""
    year = datetime.now().year
    number = random.randint(1, 999)
    
    data = {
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
    data.update(overrides)
    return data


def generate_workflow(**overrides) -> Dict[str, Any]:
    """Generate workflow test data."""
    data = {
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
    data.update(overrides)
    return data


def generate_notification(**overrides) -> Dict[str, Any]:
    """Generate notification test data."""
    data = {
        "type": random.choice(["info", "success", "warning", "error"]),
        "category": random.choice(["account", "workspace", "workflow", "system"]),
        "priority": random.choice(["low", "normal", "high", "urgent"]),
        "title": fake.sentence(nb_words=5),
        "message": fake.text(max_nb_chars=200),
        "channels": ["in_app", "email"]
    }
    data.update(overrides)
    return data


def generate_file(**overrides) -> Dict[str, Any]:
    """Generate file upload test data."""
    extension = random.choice([".pdf", ".xlsx", ".docx", ".png", ".jpg"])
    
    data = {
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
    data.update(overrides)
    return data


def generate_uuid() -> str:
    """Generate a random UUID string."""
    return str(uuid4())


def generate_slug(text: str) -> str:
    """Generate a URL-safe slug from text."""
    return text.lower().replace(" ", "-").replace("_", "-")


def generate_password(
    length: int = 12,
    include_special: bool = True,
    include_digits: bool = True
) -> str:
    """Generate a secure password."""
    chars = string.ascii_letters
    if include_digits:
        chars += string.digits
    if include_special:
        chars += "!@#$%^&*"
    
    password = "".join(random.choice(chars) for _ in range(length))
    
    # Ensure at least one of each required character type
    if include_special and not any(c in "!@#$%^&*" for c in password):
        password = password[:-1] + random.choice("!@#$%^&*")
    if include_digits and not any(c.isdigit() for c in password):
        password = password[:-1] + random.choice(string.digits)
    if not any(c.isupper() for c in password):
        password = password[:-1] + random.choice(string.ascii_uppercase)
    if not any(c.islower() for c in password):
        password = password[:-1] + random.choice(string.ascii_lowercase)
    
    return password


def generate_datetime_range(
    start_days_from_now: int = -30,
    end_days_from_now: int = 30
) -> tuple[datetime, datetime]:
    """Generate a datetime range."""
    start = datetime.now() + timedelta(days=start_days_from_now)
    end = datetime.now() + timedelta(days=end_days_from_now)
    return start, end