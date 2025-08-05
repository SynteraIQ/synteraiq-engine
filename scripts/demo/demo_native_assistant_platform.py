#!/usr/bin/env python3
"""
Demo: Native Assistant Platform for Non-Tech Enterprises

This demo shows how non-technical enterprise companies can build,
deploy, and manage their own native AI assistants using our platform.
"""

import asyncio
import json
from typing import Any, Dict

from native_assistant_platform import (
    EnterpriseDashboard,
    OneClickDeployment,
    VisualAssistantBuilder,
)


async def demo_healthcare_assistant():
    """Demo: Healthcare company building a patient intake assistant"""
    print("🏥 DEMO: Healthcare Company Building Patient Intake Assistant")
    print("=" * 60)

    # Step 1: Company data
    healthcare_company = {
        "company_name": "City General Hospital",
        "industry": "healthcare",
        "size": "500+ employees",
        "use_case": "patient_intake",
    }

    # Step 2: Use visual builder to create assistant
    builder = VisualAssistantBuilder()

    # Show available templates
    templates = builder.get_available_templates("healthcare")
    print(f"\n📋 Available templates for healthcare: {len(templates)}")
    for template in templates:
        print(
            f"  • {template.name} ({template.complexity}) - {template.estimated_time}"
        )

    # Create assistant from template
    assistant = builder.create_assistant_from_template(
        "appointment_scheduler", healthcare_company
    )

    print(f"\n✅ Created assistant: {assistant.name}")
    print(f"   Description: {assistant.description}")
    print(f"   Agents: {', '.join(assistant.agents)}")
    print(f"   Fields: {len(assistant.fields)} form fields")

    # Step 3: Test the assistant
    print(f"\n🧪 Testing assistant with sample data...")

    test_request = {
        "patient_name": "John Smith",
        "appointment_type": "consultation",
        "preferred_date": "2024-02-15",
        "notes": "Follow-up appointment for diabetes management",
    }

    result = await assistant.process_request(test_request)
    print(f"✅ Test successful!")
    print(f"   Response time: {result['response_time']:.2f}s")
    print(f"   Result: {json.dumps(result['result'], indent=2)}")

    return assistant


async def demo_legal_assistant():
    """Demo: Legal firm building a document review assistant"""
    print("\n⚖️ DEMO: Legal Firm Building Document Review Assistant")
    print("=" * 60)

    # Step 1: Company data
    legal_firm = {
        "company_name": "Smith & Associates Law",
        "industry": "legal",
        "size": "50 employees",
        "use_case": "document_review",
    }

    # Step 2: Create custom assistant
    builder = VisualAssistantBuilder()

    custom_config = {
        "name": "Contract Review Assistant",
        "description": "Review and analyze legal contracts for key terms and risks",
        "template": "document_processor",
        "agents": ["document_parser", "compliance_scanner", "risk_assessor"],
        "fields": [
            {
                "name": "contract_type",
                "type": "select",
                "required": True,
                "label": "Contract Type",
                "options": ["employment", "vendor", "client", "partnership"],
            },
            {
                "name": "file_upload",
                "type": "file",
                "required": True,
                "label": "Upload Contract",
            },
            {
                "name": "review_focus",
                "type": "multiselect",
                "required": False,
                "label": "Review Focus",
                "options": [
                    "liability",
                    "payment_terms",
                    "termination",
                    "confidentiality",
                ],
            },
        ],
        "workflow": {"type": "pipeline"},
        "company_data": legal_firm,
        "branding": {
            "logo": "smith_law_logo.png",
            "colors": {"primary": "#2c3e50", "secondary": "#3498db"},
        },
    }

    assistant = builder.build_custom_assistant(custom_config)

    print(f"\n✅ Created custom assistant: {assistant.name}")
    print(f"   Description: {assistant.description}")
    print(f"   Agents: {', '.join(assistant.agents)}")
    print(f"   Branding: {assistant.branding}")

    # Step 3: Test the assistant
    print(f"\n🧪 Testing assistant with sample contract...")

    test_request = {
        "contract_type": "vendor",
        "file_upload": "sample_vendor_contract.pdf",
        "review_focus": ["liability", "payment_terms"],
    }

    result = await assistant.process_request(test_request)
    print(f"✅ Test successful!")
    print(f"   Response time: {result['response_time']:.2f}s")
    print(f"   Result: {json.dumps(result['result'], indent=2)}")

    return assistant


async def demo_manufacturing_assistant():
    """Demo: Manufacturing company building a quality control assistant"""
    print("\n🏭 DEMO: Manufacturing Company Building Quality Control Assistant")
    print("=" * 60)

    # Step 1: Company data
    manufacturing_company = {
        "company_name": "Precision Manufacturing Co.",
        "industry": "manufacturing",
        "size": "200 employees",
        "use_case": "quality_control",
    }

    # Step 2: Create assistant from template
    builder = VisualAssistantBuilder()

    assistant = builder.create_assistant_from_template(
        "data_analyst", manufacturing_company
    )

    # Customize for quality control
    assistant.name = "Quality Control Assistant"
    assistant.description = (
        "Monitor and analyze quality control data for manufacturing processes"
    )
    assistant.agents.extend(["anomaly_detector", "quality_scorer"])

    print(f"\n✅ Created assistant: {assistant.name}")
    print(f"   Description: {assistant.description}")
    print(f"   Agents: {', '.join(assistant.agents)}")

    # Step 3: Test the assistant
    print(f"\n🧪 Testing assistant with quality data...")

    test_request = {
        "data_source": "quality_metrics_jan2024.csv",
        "analysis_type": "trend_analysis",
        "output_format": "dashboard",
    }

    result = await assistant.process_request(test_request)
    print(f"✅ Test successful!")
    print(f"   Response time: {result['response_time']:.2f}s")
    print(f"   Result: {json.dumps(result['result'], indent=2)}")

    return assistant


async def demo_deployment():
    """Demo: One-click deployment of assistants"""
    print("\n🚀 DEMO: One-Click Deployment")
    print("=" * 60)

    # Create deployment engine
    deployment = OneClickDeployment()

    # Deploy healthcare assistant
    healthcare_assistant = await demo_healthcare_assistant()

    print(f"\n🚀 Deploying {healthcare_assistant.name}...")

    deployment_config = {
        "environment": "production",
        "cloud_provider": "aws",
        "region": "us-east-1",
        "instance_type": "t3.medium",
        "auto_scaling": True,
        "monitoring": True,
    }

    deployment_result = deployment.deploy_assistant(
        healthcare_assistant, deployment_config
    )

    if deployment_result.success:
        print(f"✅ Deployment successful!")
        print(f"   Deployment ID: {deployment_result.deployment_id}")
        print(f"   API Endpoint: {deployment_result.api_endpoint}")
        print(f"   Web Interface: {deployment_result.web_interface_url}")
        print(f"   Mobile SDK: {deployment_result.mobile_sdk}")
    else:
        print(f"❌ Deployment failed: {deployment_result.error}")


async def demo_dashboard():
    """Demo: Enterprise dashboard for managing assistants"""
    print("\n📊 DEMO: Enterprise Dashboard")
    print("=" * 60)

    # Create dashboard for a company
    company_id = "city_general_hospital"
    dashboard = EnterpriseDashboard(company_id)

    # Get dashboard data
    dashboard_data = dashboard.get_dashboard_data()

    print(f"\n📊 Dashboard for City General Hospital")
    print(f"   Total Assistants: {dashboard_data.total_assistants}")
    print(f"   Active Assistants: {dashboard_data.active_assistants}")
    print(f"   Total Requests: {dashboard_data.total_requests:,}")
    print(f"   Success Rate: {dashboard_data.success_rate:.1%}")
    print(f"   Cost Savings: ${dashboard_data.cost_savings:,}")

    # Get analytics for specific assistant
    assistant_id = "patient_intake_assistant"
    analytics = dashboard.get_assistant_analytics(assistant_id)

    print(f"\n📈 Analytics for Patient Intake Assistant")
    print(f"   Request Count: {analytics.request_count:,}")
    print(f"   Success Rate: {analytics.success_rate:.1%}")
    print(f"   Avg Response Time: {analytics.avg_response_time:.2f}s")
    print(f"   User Satisfaction: {analytics.user_satisfaction}/5.0")
    print(f"   Cost per Request: ${analytics.cost_per_request:.2f}")


async def demo_complete_workflow():
    """Demo: Complete workflow from building to deployment"""
    print("\n🎯 COMPLETE WORKFLOW DEMO")
    print("=" * 60)

    print("\n1️⃣ BUILDING ASSISTANT")
    print("-" * 30)

    # Company wants to build a customer service assistant
    retail_company = {
        "company_name": "Fashion Forward Retail",
        "industry": "retail",
        "size": "100 employees",
        "use_case": "customer_service",
    }

    builder = VisualAssistantBuilder()

    # Show available templates
    templates = builder.get_available_templates("retail")
    print(f"Available templates for retail: {len(templates)}")

    # Create assistant from template
    assistant = builder.create_assistant_from_template(
        "customer_service", retail_company
    )

    print(f"✅ Created: {assistant.name}")

    print("\n2️⃣ TESTING ASSISTANT")
    print("-" * 30)

    # Test with sample customer inquiry
    test_request = {
        "customer_id": "CUST12345",
        "inquiry": "I ordered a dress last week but it hasn't arrived yet. Can you help me track my order?",
        "priority": "medium",
        "category": "order_tracking",
    }

    result = await assistant.process_request(test_request)
    print(f"✅ Test successful! Response time: {result['response_time']:.2f}s")

    print("\n3️⃣ DEPLOYING ASSISTANT")
    print("-" * 30)

    # Deploy to production
    deployment = OneClickDeployment()

    deployment_config = {
        "environment": "production",
        "cloud_provider": "aws",
        "region": "us-east-1",
        "auto_scaling": True,
    }

    deployment_result = deployment.deploy_assistant(assistant, deployment_config)

    if deployment_result.success:
        print(f"✅ Deployed successfully!")
        print(f"   API: {deployment_result.api_endpoint}")
        print(f"   Web: {deployment_result.web_interface_url}")
    else:
        print(f"❌ Deployment failed: {deployment_result.error}")

    print("\n4️⃣ MONITORING PERFORMANCE")
    print("-" * 30)

    # Monitor performance
    dashboard = EnterpriseDashboard("fashion_forward_retail")
    dashboard_data = dashboard.get_dashboard_data()

    print(f"📊 Performance Summary:")
    print(f"   Success Rate: {dashboard_data.success_rate:.1%}")
    print(f"   Cost Savings: ${dashboard_data.cost_savings:,}")
    print(f"   Total Requests: {dashboard_data.total_requests:,}")

    print("\n🎉 COMPLETE! The company now has a fully functional AI assistant!")
    print("   • Built in minutes (not months)")
    print("   • No technical expertise required")
    print("   • Deployed with one click")
    print("   • Monitoring and analytics included")


async def main():
    """Run all demos"""
    print("🎯 NATIVE ASSISTANT PLATFORM DEMO")
    print("Building AI Assistants for Non-Tech Enterprises")
    print("=" * 60)

    # Run individual demos
    await demo_healthcare_assistant()
    await demo_legal_assistant()
    await demo_manufacturing_assistant()
    await demo_deployment()
    await demo_dashboard()

    # Run complete workflow demo
    await demo_complete_workflow()

    print("\n" + "=" * 60)
    print("🎯 DEMO COMPLETE!")
    print("\nKey Benefits Demonstrated:")
    print("✅ No technical expertise required")
    print("✅ Pre-built templates for common use cases")
    print("✅ Visual builder interface")
    print("✅ One-click deployment")
    print("✅ Built-in monitoring and analytics")
    print("✅ Industry-specific solutions")
    print("✅ Customizable branding and workflows")


if __name__ == "__main__":
    asyncio.run(main())
