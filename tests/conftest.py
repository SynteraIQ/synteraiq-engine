"""
Test configuration and shared fixtures for SynteraIQ CapEx MVP

This module provides shared pytest fixtures and configuration for all test modules.
"""

import pytest
import asyncio
import sys
import os
from typing import Dict, Any, List
from unittest.mock import Mock, AsyncMock, patch

# Add project root to Python path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

# Mock the context_ingestion module to avoid dependency issues in tests
class MockContextIngestion:
    @staticmethod
    def chunk_documents(files):
        """Mock implementation of chunk_documents"""
        chunks = []
        for file_obj in files:
            if isinstance(file_obj, dict):
                content = file_obj.get('content', file_obj.get('text', ''))
                filename = file_obj.get('filename', 'mock_file.txt')
            else:
                content = str(file_obj)
                filename = 'mock_file.txt'
            
            # Simple chunking - split by sentences
            sentences = content.split('. ')
            for i, sentence in enumerate(sentences):
                if sentence.strip():
                    chunks.append({
                        'filename': filename,
                        'text': sentence.strip() + '.',
                        'chunk_id': i
                    })
        return chunks

# Replace the real module with our mock for testing
sys.modules['context_ingestion.ingestion'] = MockContextIngestion()


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def sample_user_context():
    """Sample user context for testing"""
    return """
    Software Development Project: Customer Management System
    
    We need a new CRM system to replace our legacy database.
    Budget estimate: $750,000
    Expected annual savings: $200,000
    Timeline: 12 months
    Department: Information Technology
    """


@pytest.fixture
def sample_infrastructure_context():
    """Sample infrastructure project context"""
    return """
    Data Center Infrastructure Modernization
    
    Replace 20 physical servers with virtualized infrastructure.
    Total project cost: $2,500,000
    Annual cost savings: $400,000
    Payback period: 6.25 years
    """


@pytest.fixture
def sample_equipment_context():
    """Sample equipment purchase context"""
    return """
    Manufacturing Equipment Acquisition
    Proposal ID: MEQ-2024-015
    
    Purchase cost: $850,000
    Installation: $150,000
    Total: $1,000,000
    Annual savings: $180,000
    """


@pytest.fixture
def sample_file_data():
    """Sample file data for testing file processing"""
    return [
        {
            'filename': 'project_proposal.txt',
            'content_type': 'text/plain',
            'content': 'Office renovation project. Estimated cost: $450,000. Expected completion: 6 months.'
        },
        {
            'filename': 'budget_breakdown.txt',
            'content_type': 'text/plain', 
            'content': 'Construction: $300,000, Furniture: $100,000, IT equipment: $50,000'
        }
    ]


@pytest.fixture
def mock_agent_response():
    """Mock agent response for testing"""
    def _create_response(success=True, confidence=0.8, output_data=None):
        from agents.base_agent import AgentResponse, AgentType
        return AgentResponse(
            agent_type=AgentType.COST_EXTRACTOR,
            output_data=output_data or {"estimated_cost": 150000},
            confidence=confidence,
            success=success,
            processing_time_ms=50.0,
            metadata={"test": True}
        )
    return _create_response


@pytest.fixture
def mock_orchestrator():
    """Mock orchestrator for testing"""
    with patch('agents.base_agent.get_orchestrator') as mock:
        orchestrator = Mock()
        orchestrator._agents = {}
        orchestrator.list_capabilities.return_value = {
            'cost_extractor': ['cost_extraction'],
            'proposal_number': ['number_generation'],
            'roi_estimator': ['roi_calculation']
        }
        mock.return_value = orchestrator
        yield orchestrator


@pytest.fixture
def cost_extraction_test_cases():
    """Test cases for cost extraction"""
    return [
        {
            "text": "The total project cost is $1,250,000 for this software implementation.",
            "expected_cost": 1250000,
            "description": "Direct cost statement"
        },
        {
            "text": "Budget: $500,000. Equipment cost: USD 150,000.",
            "expected_cost": 500000,
            "description": "Multiple costs - should extract primary"
        },
        {
            "text": "Technology upgrade project for improving efficiency.",
            "expected_cost": None,
            "description": "No explicit cost mentioned"
        }
    ]


@pytest.fixture
def roi_calculation_test_cases():
    """Test cases for ROI calculations"""
    return [
        {
            "cost": 100000,
            "annual_benefits": 25000,
            "expected_roi": 25.0,
            "description": "Basic ROI calculation"
        },
        {
            "cost": 500000,
            "annual_benefits": 150000,
            "expected_roi": 30.0,
            "description": "Higher investment ROI"
        },
        {
            "cost": 0,
            "annual_benefits": 50000,
            "expected_roi": 0,
            "description": "Zero cost edge case"
        }
    ]


@pytest.fixture
def proposal_number_test_cases():
    """Test cases for proposal number extraction/generation"""
    return [
        {
            "text": "Proposal ID: MEQ-2024-015",
            "expected_pattern": r"MEQ-2024-015",
            "description": "Direct proposal ID extraction"
        },
        {
            "text": "Software development project for Q2 2024",
            "expected_pattern": r"PROP-2024-\d{3}",
            "description": "Generated proposal number"
        }
    ]


class TestDataFactory:
    """Factory for creating test data"""
    
    @staticmethod
    def create_capex_form_data(**kwargs):
        """Create sample CapEx form data"""
        default_data = {
            "proposal_number": "TEST-2024-001",
            "project_name": "Test Project",
            "department": "IT",
            "estimated_cost": 150000,
            "roi_percentage": 25.0,
            "project_summary": "Test project summary"
        }
        default_data.update(kwargs)
        return default_data
    
    @staticmethod
    def create_agent_request_data(**kwargs):
        """Create sample agent request data"""
        default_data = {
            "user_context_text": "Test project context",
            "files": []
        }
        default_data.update(kwargs)
        return default_data


@pytest.fixture
def test_data_factory():
    """Provide test data factory"""
    return TestDataFactory


# Performance testing fixtures
@pytest.fixture
def performance_threshold():
    """Performance thresholds for testing"""
    return {
        "agent_processing_time_ms": 100,
        "orchestrator_processing_time_s": 2.0,
        "api_response_time_s": 5.0
    }


# Logging configuration for tests
import logging
logging.basicConfig(
    level=logging.WARNING,  # Reduce noise in tests
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# Suppress third-party warnings during testing
import warnings
warnings.filterwarnings('ignore', category=UserWarning)
warnings.filterwarnings('ignore', module='urllib3')