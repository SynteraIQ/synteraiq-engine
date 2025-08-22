#!/usr/bin/env python3
"""
CapEx Autofill MVP Complete Test

End-to-end test demonstrating the complete autofill functionality.
"""

import asyncio
import json
from datetime import datetime
from decimal import Decimal
from typing import Dict, Any

# Test with mock LLM responses for deterministic testing
from unittest.mock import AsyncMock, MagicMock, patch


async def test_autofill_with_invoice():
    """Test autofilling from an invoice document"""
    
    # Sample invoice content
    invoice_content = """
    INVOICE
    
    Invoice Number: INV-2024-001234
    Date: January 15, 2024
    
    From:
    TechCorp Solutions Inc.
    123 Tech Street
    San Francisco, CA 94105
    Tax ID: 12-3456789
    
    To:
    Example Corporation
    456 Business Ave
    New York, NY 10001
    
    Description: Enterprise Software License and Implementation
    
    Line Items:
    1. Software License (Enterprise Edition) - 50 users     $150,000.00
    2. Implementation Services - 240 hours @ $250/hr        $60,000.00
    3. Training Services - 5 days @ $2,000/day             $10,000.00
    4. First Year Support and Maintenance                   $30,000.00
    
    Subtotal: $250,000.00
    Tax (8.875%): $22,187.50
    
    TOTAL DUE: $272,187.50
    
    Payment Terms: Net 30
    Due Date: February 14, 2024
    
    Project Timeline: 3 months from payment
    Expected ROI: 35% cost reduction in operational expenses
    """
    
    from core_platform.services.autofill_service import CapExAutofillService
    
    # Initialize service with mock LLM
    service = CapExAutofillService()
    
    # Mock the LLM response
    mock_llm_response = {
        "content": json.dumps({
            "invoice_metadata": {
                "invoice_number": "INV-2024-001234",
                "invoice_date": "2024-01-15",
                "due_date": "2024-02-14",
                "currency": "USD",
                "payment_terms": "Net 30"
            },
            "vendor_information": {
                "company_name": "TechCorp Solutions Inc.",
                "address": "123 Tech Street, San Francisco, CA 94105",
                "tax_id": "12-3456789"
            },
            "line_items": [
                {
                    "description": "Software License (Enterprise Edition) - 50 users",
                    "quantity": 1,
                    "unit_price": 150000,
                    "line_total": 150000
                },
                {
                    "description": "Implementation Services",
                    "quantity": 240,
                    "unit_price": 250,
                    "line_total": 60000
                },
                {
                    "description": "Training Services",
                    "quantity": 5,
                    "unit_price": 2000,
                    "line_total": 10000
                },
                {
                    "description": "First Year Support and Maintenance",
                    "quantity": 1,
                    "unit_price": 30000,
                    "line_total": 30000
                }
            ],
            "financial_summary": {
                "subtotal": 250000,
                "tax_amount": 22187.50,
                "total_amount_due": 272187.50
            }
        })
    }
    
    with patch.object(service.llm_client, 'execute', new_callable=AsyncMock) as mock_execute:
        mock_execute.return_value = mock_llm_response
        
        # Test autofill
        result = await service.autofill_from_documents(
            documents=[{
                "filename": "invoice_INV-2024-001234.pdf",
                "content": invoice_content,
                "type": "application/pdf"
            }]
        )
    
    print("\n" + "="*50)
    print("INVOICE AUTOFILL TEST RESULTS")
    print("="*50)
    print(f"Vendor Name: {result.get('vendor_name')}")
    print(f"Budget Requested: ${result.get('budget_requested'):,.2f}")
    print(f"Currency: {result.get('currency')}")
    print(f"Invoice Number: {result.get('invoice_number')}")
    print(f"Payment Terms: {result.get('payment_terms')}")
    print(f"Confidence Score: {result.get('metadata', {}).get('confidence_score', 0):.2%}")
    
    # Assertions
    assert result.get('vendor_name') == "TechCorp Solutions Inc."
    assert result.get('budget_requested') == 272187.50
    assert result.get('currency') == "USD"
    assert result.get('invoice_number') == "INV-2024-001234"
    
    return result


async def test_autofill_with_proposal():
    """Test autofilling from a CapEx proposal document"""
    
    proposal_content = """
    CAPITAL EXPENDITURE PROPOSAL
    
    Project Name: Digital Transformation Initiative - Phase 2
    Department: Information Technology
    Date: January 20, 2024
    
    Executive Summary:
    This proposal requests approval for $500,000 in capital expenditure to modernize 
    our customer relationship management (CRM) system and integrate advanced analytics 
    capabilities.
    
    Business Justification:
    Our current CRM system is 8 years old and lacks modern features required for 
    competitive customer service. This investment will:
    - Reduce customer response time by 40%
    - Increase sales team productivity by 30%
    - Enable predictive analytics for customer retention
    - Integrate with our existing ERP system
    
    Cost Breakdown:
    - Software Licenses: $200,000
    - Implementation Services: $150,000
    - Data Migration: $50,000
    - Training and Change Management: $40,000
    - Contingency (10%): $44,000
    - Hardware Upgrades: $16,000
    
    Total Investment: $500,000
    
    Expected ROI:
    - Payback Period: 2.5 years
    - NPV (5 years): $750,000
    - IRR: 28%
    
    Timeline:
    - Phase 1 (Q1 2024): Requirements and vendor selection
    - Phase 2 (Q2 2024): Implementation and configuration
    - Phase 3 (Q3 2024): Data migration and testing
    - Phase 4 (Q4 2024): Training and go-live
    
    Risks:
    - Data migration complexity
    - User adoption challenges
    - Integration with legacy systems
    """
    
    from core_platform.services.autofill_service import CapExAutofillService
    
    service = CapExAutofillService()
    
    # Mock the LLM response for proposal extraction
    mock_llm_response = {
        "content": json.dumps({
            "project_info": {
                "name": "Digital Transformation Initiative - Phase 2",
                "description": "Modernize CRM system and integrate advanced analytics capabilities",
                "category": "IT",
                "timeline": "12 months (Q1 2024 - Q4 2024)",
                "department": "Information Technology"
            },
            "financial": {
                "total_cost": 500000,
                "cost_breakdown": {
                    "Software Licenses": 200000,
                    "Implementation Services": 150000,
                    "Data Migration": 50000,
                    "Training and Change Management": 40000,
                    "Contingency": 44000,
                    "Hardware Upgrades": 16000
                },
                "payment_schedule": "Quarterly based on milestones",
                "funding_source": "IT Capital Budget"
            },
            "justification": {
                "business_need": "Current CRM system is 8 years old and lacks modern features required for competitive customer service",
                "benefits": [
                    "Reduce customer response time by 40%",
                    "Increase sales team productivity by 30%",
                    "Enable predictive analytics for customer retention",
                    "Integrate with existing ERP system"
                ],
                "roi_estimate": "28% IRR",
                "payback_period": "2.5 years",
                "success_metrics": [
                    "Customer response time reduction",
                    "Sales team productivity increase",
                    "System integration completion"
                ]
            },
            "risks_dependencies": {
                "risks": [
                    "Data migration complexity",
                    "User adoption challenges",
                    "Integration with legacy systems"
                ],
                "dependencies": ["ERP system availability", "IT team resources"],
                "required_resources": ["Project manager", "Technical team", "Training resources"]
            }
        })
    }
    
    with patch.object(service.llm_client, 'execute', new_callable=AsyncMock) as mock_execute:
        mock_execute.return_value = mock_llm_response
        
        result = await service.autofill_from_documents(
            documents=[{
                "filename": "capex_proposal_2024.pdf",
                "content": proposal_content,
                "type": "application/pdf"
            }]
        )
    
    print("\n" + "="*50)
    print("PROPOSAL AUTOFILL TEST RESULTS")
    print("="*50)
    print(f"Project Name: {result.get('name')}")
    print(f"Description: {result.get('description')}")
    print(f"Budget Requested: ${result.get('budget_requested'):,.2f}")
    print(f"Payback Period: {result.get('payback_period')}")
    print(f"Department: {result.get('department')}")
    print(f"Priority: {result.get('priority')}")
    print(f"Confidence Score: {result.get('metadata', {}).get('confidence_score', 0):.2%}")
    
    # Print cost breakdown
    if result.get('cost_breakdown'):
        print("\nCost Breakdown:")
        for item, cost in result['cost_breakdown'].items():
            print(f"  - {item}: ${cost:,.2f}")
    
    # Assertions
    assert result.get('name') == "Digital Transformation Initiative - Phase 2"
    assert result.get('budget_requested') == 500000
    assert result.get('department') == "Information Technology"
    assert result.get('priority') == "high"  # Auto-determined based on budget
    
    return result


async def test_autofill_multi_document():
    """Test autofilling from multiple documents"""
    
    # Document 1: Quote
    quote_content = """
    QUOTATION #Q-2024-5678
    Valid Until: March 31, 2024
    
    CloudTech Systems
    Quote for: Example Corporation
    
    Cloud Infrastructure Upgrade
    - 100 Virtual Machines: $50,000/year
    - Storage (10TB): $15,000/year
    - Backup Services: $10,000/year
    - Professional Services: $25,000 (one-time)
    
    Total First Year Cost: $100,000
    Recurring Annual Cost: $75,000
    """
    
    # Document 2: Requirements
    requirements_content = """
    PROJECT REQUIREMENTS
    
    Objective: Migrate on-premise infrastructure to cloud
    
    Business Case:
    - Reduce infrastructure costs by 30%
    - Improve system availability to 99.99%
    - Enable global scaling capabilities
    - Reduce maintenance overhead
    
    Timeline: 6 months implementation
    Expected Savings: $200,000/year after year 2
    """
    
    from core_platform.services.autofill_service import CapExAutofillService
    
    service = CapExAutofillService()
    
    # Mock responses for multiple documents
    mock_responses = [
        # Quote response
        {
            "content": json.dumps({
                "document_identification": {
                    "document_type": "quote",
                    "document_number": "Q-2024-5678"
                },
                "entities": {
                    "organizations": [{"name": "CloudTech Systems"}]
                },
                "financial_data": {
                    "total_amount": 100000,
                    "currency": "USD"
                },
                "key_information": {
                    "description": "Cloud Infrastructure Upgrade",
                    "validity_date": "2024-03-31"
                }
            })
        },
        # Requirements response
        {
            "content": json.dumps({
                "key_information": {
                    "description": "Migrate on-premise infrastructure to cloud",
                    "timeline": "6 months"
                },
                "financial_data": {
                    "savings": 200000
                }
            })
        }
    ]
    
    with patch.object(service.llm_client, 'execute', new_callable=AsyncMock) as mock_execute:
        mock_execute.side_effect = mock_responses * 2  # Enough for both documents
        
        result = await service.autofill_from_documents(
            documents=[
                {
                    "filename": "quote_Q-2024-5678.pdf",
                    "content": quote_content,
                    "type": "application/pdf"
                },
                {
                    "filename": "requirements.docx",
                    "content": requirements_content,
                    "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                }
            ]
        )
    
    print("\n" + "="*50)
    print("MULTI-DOCUMENT AUTOFILL TEST RESULTS")
    print("="*50)
    print(f"Vendor: {result.get('vendor_name')}")
    print(f"Description: {result.get('description')}")
    print(f"Budget: ${result.get('budget_requested'):,.2f}")
    print(f"Timeline: {result.get('timeline')}")
    print(f"Documents Processed: {result.get('metadata', {}).get('documents_processed')}")
    print(f"Confidence Score: {result.get('metadata', {}).get('confidence_score', 0):.2%}")
    
    # Assertions
    assert result.get('vendor_name') == "CloudTech Systems"
    assert result.get('budget_requested') == 100000
    assert result.get('metadata', {}).get('documents_processed') == 2
    
    return result


async def test_validation():
    """Test validation of autofilled data"""
    
    from api_gateway.routers.finance.capex_autofill import validate_autofilled_data
    
    # Test data with some issues
    test_data = {
        "name": "Test Project",
        "budget_requested": "1500000",  # Will trigger warning
        "description": "Test description",
        "expected_completion_date": "2023-01-01"  # Past date
    }
    
    # Mock dependencies
    mock_session = AsyncMock()
    mock_account_id = "123e4567-e89b-12d3-a456-426614174000"
    mock_user_id = "987e6543-e21b-12d3-a456-426614174000"
    
    result = await validate_autofilled_data(
        data=test_data,
        session=mock_session,
        account_id=mock_account_id,
        user_id=mock_user_id
    )
    
    print("\n" + "="*50)
    print("VALIDATION TEST RESULTS")
    print("="*50)
    print(f"Valid: {result['valid']}")
    print(f"Errors: {result['errors']}")
    print(f"Warnings: {result['warnings']}")
    print(f"Enhancements: {result['enhancements']}")
    
    # Assertions
    assert result['valid'] == True
    assert len(result['warnings']) > 0  # Should have warning about past date
    assert 'suggested_priority' in result['enhancements']
    
    return result


async def main():
    """Run all tests"""
    print("\n" + "="*70)
    print(" CAPEX AUTOFILL MVP - COMPLETE TEST SUITE")
    print("="*70)
    
    # Test 1: Invoice extraction
    print("\n[TEST 1] Testing invoice document extraction...")
    invoice_result = await test_autofill_with_invoice()
    print("✅ Invoice extraction test passed!")
    
    # Test 2: Proposal extraction
    print("\n[TEST 2] Testing proposal document extraction...")
    proposal_result = await test_autofill_with_proposal()
    print("✅ Proposal extraction test passed!")
    
    # Test 3: Multi-document extraction
    print("\n[TEST 3] Testing multi-document extraction...")
    multi_result = await test_autofill_multi_document()
    print("✅ Multi-document extraction test passed!")
    
    # Test 4: Validation
    print("\n[TEST 4] Testing data validation...")
    validation_result = await test_validation()
    print("✅ Validation test passed!")
    
    print("\n" + "="*70)
    print(" ALL TESTS PASSED! 🎉")
    print("="*70)
    
    print("\n📋 SUMMARY:")
    print(f"  - Invoice extraction: Extracted ${invoice_result.get('budget_requested'):,.2f}")
    print(f"  - Proposal extraction: Extracted '{proposal_result.get('name')}'")
    print(f"  - Multi-document: Processed {multi_result.get('metadata', {}).get('documents_processed')} documents")
    print(f"  - Validation: Detected {len(validation_result.get('warnings', []))} warnings")
    
    print("\n✨ The CapEx Autofill MVP is ready for use!")
    print("   - Extracts data from invoices, quotes, and proposals")
    print("   - Merges data from multiple documents")
    print("   - Validates and enhances extracted data")
    print("   - Provides confidence scores and suggestions")


if __name__ == "__main__":
    asyncio.run(main())