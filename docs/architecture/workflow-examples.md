# Generic Workflow Examples Across Domains

## 1. Document Intelligence Workflow

**Domain**: Operations  
**Purpose**: Extract, analyze, and store information from documents

```json
{
  "name": "Document Intelligence Pipeline",
  "domain": "operations",
  "slug": "document-intelligence",
  "version": "1.0.0",
  
  "agents": {
    "ocr_agent": {
      "type": "transformation",
      "engine": "tesseract",
      "config": { "language": "en", "dpi": 300 }
    },
    "classifier": {
      "type": "ai",
      "engine": "document-classifier",
      "config": { "model": "invoice-classifier-v2" }
    },
    "extractor": {
      "type": "ai", 
      "engine": "gpt-4-vision",
      "config": { 
        "prompt": "Extract all line items, amounts, and dates"
      }
    },
    "validator": {
      "type": "validation",
      "engine": "business-rules",
      "config": { "rules": ["total_matches_sum", "date_is_valid"] }
    },
    "storage": {
      "type": "storage",
      "engine": "s3",
      "config": { "bucket": "processed-documents" }
    }
  },
  
  "step_groups": [
    {
      "id": "g_ingestion",
      "name": "Document Ingestion",
      "steps": [
        {
          "id": "ocr",
          "agent": "ocr_agent",
          "inputs": { "document": "{{context.document_url}}" },
          "outputs": { "text": "extracted_text" }
        },
        {
          "id": "classify",
          "agent": "classifier",
          "inputs": { "text": "{{steps.ocr.outputs.text}}" },
          "outputs": { "type": "document_type" }
        }
      ]
    },
    {
      "id": "g_extraction",
      "name": "Information Extraction",
      "steps": [
        {
          "id": "extract",
          "agent": "extractor",
          "inputs": { 
            "document": "{{context.document_url}}",
            "type": "{{steps.classify.outputs.type}}"
          },
          "outputs": { "data": "structured_data" }
        },
        {
          "id": "validate",
          "agent": "validator",
          "inputs": { "data": "{{steps.extract.outputs.data}}" }
        }
      ]
    },
    {
      "id": "g_storage",
      "name": "Storage",
      "steps": [
        {
          "id": "store",
          "agent": "storage",
          "inputs": { 
            "data": "{{steps.extract.outputs.data}}",
            "metadata": "{{steps.classify.outputs}}"
          }
        }
      ]
    }
  ]
}
```

## 2. Customer Support AI Workflow

**Domain**: Customer Service  
**Purpose**: Automated customer query resolution

```json
{
  "name": "AI Customer Support",
  "domain": "customer-service",
  "slug": "ai-support",
  "version": "1.0.0",
  
  "agents": {
    "intent_analyzer": {
      "type": "ai",
      "engine": "intent-classifier",
      "config": { "model": "support-intent-v3" }
    },
    "knowledge_search": {
      "type": "integration",
      "engine": "vector-db",
      "config": { "index": "support-knowledge" }
    },
    "response_generator": {
      "type": "ai",
      "engine": "claude-3",
      "config": { 
        "system": "You are a helpful customer support agent",
        "max_tokens": 500
      }
    },
    "sentiment_analyzer": {
      "type": "ai",
      "engine": "sentiment-model",
      "config": {}
    },
    "escalation_router": {
      "type": "decision",
      "engine": "rules-engine",
      "config": {
        "rules": [
          "if sentiment < -0.5 then escalate",
          "if intent == 'complaint' then escalate"
        ]
      }
    },
    "ticket_creator": {
      "type": "integration",
      "engine": "zendesk-api",
      "config": {}
    }
  },
  
  "step_groups": [
    {
      "id": "g_analysis",
      "name": "Query Analysis",
      "execution_type": "parallel",
      "steps": [
        {
          "id": "analyze_intent",
          "agent": "intent_analyzer",
          "inputs": { "query": "{{context.customer_query}}" }
        },
        {
          "id": "analyze_sentiment",
          "agent": "sentiment_analyzer",
          "inputs": { "text": "{{context.customer_query}}" }
        }
      ]
    },
    {
      "id": "g_resolution",
      "name": "Resolution",
      "steps": [
        {
          "id": "search_knowledge",
          "agent": "knowledge_search",
          "inputs": { 
            "query": "{{context.customer_query}}",
            "intent": "{{steps.analyze_intent.outputs.intent}}"
          }
        },
        {
          "id": "generate_response",
          "agent": "response_generator",
          "inputs": {
            "query": "{{context.customer_query}}",
            "context": "{{steps.search_knowledge.outputs.results}}",
            "intent": "{{steps.analyze_intent.outputs.intent}}"
          }
        }
      ]
    },
    {
      "id": "g_escalation",
      "name": "Escalation Check",
      "steps": [
        {
          "id": "check_escalation",
          "agent": "escalation_router",
          "inputs": {
            "sentiment": "{{steps.analyze_sentiment.outputs.score}}",
            "intent": "{{steps.analyze_intent.outputs.intent}}"
          }
        },
        {
          "id": "create_ticket",
          "agent": "ticket_creator",
          "condition": "{{steps.check_escalation.outputs.escalate == true}}",
          "inputs": {
            "customer": "{{context.customer_id}}",
            "query": "{{context.customer_query}}",
            "ai_response": "{{steps.generate_response.outputs.response}}",
            "priority": "{{steps.check_escalation.outputs.priority}}"
          }
        }
      ]
    }
  ]
}
```

## 3. Data Pipeline Workflow

**Domain**: Data Engineering  
**Purpose**: ETL pipeline with quality checks

```json
{
  "name": "Customer Data Pipeline",
  "domain": "data-engineering",
  "slug": "customer-etl",
  "version": "2.0.0",
  
  "agents": {
    "extractor": {
      "type": "integration",
      "engine": "database",
      "config": { 
        "source": "mysql://crm-db",
        "query": "SELECT * FROM customers WHERE updated_at > :last_run"
      }
    },
    "quality_checker": {
      "type": "validation",
      "engine": "great-expectations",
      "config": { "suite": "customer_data_quality" }
    },
    "transformer": {
      "type": "transformation",
      "engine": "spark",
      "config": { "job": "customer_transformation.py" }
    },
    "anomaly_detector": {
      "type": "ai",
      "engine": "isolation-forest",
      "config": { "threshold": 0.95 }
    },
    "loader": {
      "type": "storage",
      "engine": "snowflake",
      "config": { "warehouse": "ANALYTICS", "table": "dim_customer" }
    },
    "alerter": {
      "type": "notification",
      "engine": "slack",
      "config": { "channel": "#data-alerts" }
    }
  },
  
  "step_groups": [
    {
      "id": "g_extract",
      "name": "Data Extraction",
      "steps": [
        {
          "id": "extract",
          "agent": "extractor",
          "inputs": { "last_run": "{{context.last_run_timestamp}}" },
          "outputs": { "records": "raw_data", "count": "record_count" }
        }
      ]
    },
    {
      "id": "g_quality",
      "name": "Quality Assurance",
      "execution_type": "parallel",
      "steps": [
        {
          "id": "check_quality",
          "agent": "quality_checker",
          "inputs": { "data": "{{steps.extract.outputs.raw_data}}" },
          "outputs": { "passed": "quality_passed", "report": "quality_report" }
        },
        {
          "id": "detect_anomalies",
          "agent": "anomaly_detector",
          "inputs": { "data": "{{steps.extract.outputs.raw_data}}" },
          "outputs": { "anomalies": "anomaly_list" }
        }
      ]
    },
    {
      "id": "g_transform",
      "name": "Transformation",
      "condition": "{{steps.check_quality.outputs.quality_passed == true}}",
      "steps": [
        {
          "id": "transform",
          "agent": "transformer",
          "inputs": { 
            "data": "{{steps.extract.outputs.raw_data}}",
            "anomalies": "{{steps.detect_anomalies.outputs.anomaly_list}}"
          },
          "outputs": { "transformed": "clean_data" }
        }
      ]
    },
    {
      "id": "g_load",
      "name": "Loading",
      "steps": [
        {
          "id": "load",
          "agent": "loader",
          "inputs": { "data": "{{steps.transform.outputs.clean_data}}" }
        },
        {
          "id": "notify",
          "agent": "alerter",
          "inputs": {
            "message": "Pipeline completed: {{steps.extract.outputs.count}} records processed",
            "quality_report": "{{steps.check_quality.outputs.report}}"
          }
        }
      ]
    }
  ]
}
```

## 4. DevOps CI/CD Workflow

**Domain**: Engineering  
**Purpose**: Automated deployment pipeline

```json
{
  "name": "Microservice Deployment",
  "domain": "engineering",
  "slug": "microservice-deploy",
  "version": "3.1.0",
  
  "agents": {
    "code_scanner": {
      "type": "validation",
      "engine": "sonarqube",
      "config": { "quality_gate": "production" }
    },
    "security_scanner": {
      "type": "validation",
      "engine": "snyk",
      "config": { "severity": "high" }
    },
    "test_runner": {
      "type": "integration",
      "engine": "jenkins",
      "config": { "pipeline": "test-suite" }
    },
    "container_builder": {
      "type": "integration",
      "engine": "docker",
      "config": { "registry": "ecr.amazonaws.com/myapp" }
    },
    "deployer": {
      "type": "integration",
      "engine": "kubernetes",
      "config": { "namespace": "production" }
    },
    "health_checker": {
      "type": "validation",
      "engine": "http",
      "config": { "endpoint": "/health", "timeout": 30 }
    },
    "rollback": {
      "type": "integration",
      "engine": "kubernetes",
      "config": { "action": "rollback" }
    }
  },
  
  "step_groups": [
    {
      "id": "g_validation",
      "name": "Code Validation",
      "execution_type": "parallel",
      "steps": [
        {
          "id": "scan_code",
          "agent": "code_scanner",
          "inputs": { "repo": "{{context.git_repo}}", "branch": "{{context.branch}}" }
        },
        {
          "id": "scan_security",
          "agent": "security_scanner",
          "inputs": { "repo": "{{context.git_repo}}" }
        },
        {
          "id": "run_tests",
          "agent": "test_runner",
          "inputs": { "commit": "{{context.commit_sha}}" }
        }
      ]
    },
    {
      "id": "g_build",
      "name": "Build & Package",
      "condition": "{{all_passed(g_validation)}}",
      "steps": [
        {
          "id": "build_container",
          "agent": "container_builder",
          "inputs": { 
            "commit": "{{context.commit_sha}}",
            "tag": "{{context.version}}"
          }
        }
      ]
    },
    {
      "id": "g_deploy",
      "name": "Deployment",
      "steps": [
        {
          "id": "deploy",
          "agent": "deployer",
          "inputs": { 
            "image": "{{steps.build_container.outputs.image_url}}",
            "version": "{{context.version}}"
          }
        },
        {
          "id": "health_check",
          "agent": "health_checker",
          "inputs": { "service": "{{steps.deploy.outputs.service_url}}" },
          "error_handling": {
            "on_failure": "rollback"
          }
        }
      ]
    },
    {
      "id": "g_rollback",
      "name": "Rollback",
      "condition": "{{steps.health_check.outputs.healthy == false}}",
      "steps": [
        {
          "id": "rollback",
          "agent": "rollback",
          "inputs": { "deployment": "{{steps.deploy.outputs.deployment_id}}" }
        }
      ]
    }
  ]
}
```

## 5. CapEx Approval (Reimagined as Generic Workflow)

**Domain**: Finance  
**Purpose**: Capital expenditure approval process

```json
{
  "name": "CapEx Approval Process",
  "domain": "finance",
  "slug": "capex-approval",
  "version": "1.0.0",
  
  "agents": {
    "budget_validator": {
      "type": "validation",
      "engine": "business-rules",
      "config": { 
        "rules": ["within_budget", "valid_cost_center"]
      }
    },
    "risk_assessor": {
      "type": "ai",
      "engine": "risk-model",
      "config": { "model": "capex-risk-v2" }
    },
    "approval_collector": {
      "type": "decision",
      "engine": "human-in-loop",
      "config": { 
        "ui": "approval-portal",
        "notifications": true
      }
    },
    "sap_integrator": {
      "type": "integration",
      "engine": "sap",
      "config": { "module": "FI-AA" }
    },
    "document_generator": {
      "type": "transformation",
      "engine": "template-engine",
      "config": { "template": "capex-approval-letter" }
    }
  },
  
  "step_groups": [
    {
      "id": "g_validation",
      "name": "Initial Validation",
      "steps": [
        {
          "id": "validate_budget",
          "agent": "budget_validator",
          "inputs": { 
            "amount": "{{context.amount}}",
            "cost_center": "{{context.cost_center}}"
          }
        },
        {
          "id": "assess_risk",
          "agent": "risk_assessor",
          "inputs": { "proposal": "{{context.proposal_data}}" }
        }
      ]
    },
    {
      "id": "g_approvals",
      "name": "Approval Collection",
      "steps": [
        {
          "id": "finance_approval",
          "agent": "approval_collector",
          "inputs": {
            "approvers": "{{context.finance_approvers}}",
            "proposal": "{{context.proposal_data}}",
            "risk_score": "{{steps.assess_risk.outputs.score}}"
          }
        },
        {
          "id": "executive_approval",
          "agent": "approval_collector",
          "condition": "{{context.amount > 1000000}}",
          "inputs": {
            "approvers": "{{context.executive_approvers}}",
            "proposal": "{{context.proposal_data}}"
          }
        }
      ]
    },
    {
      "id": "g_finalization",
      "name": "Finalization",
      "condition": "{{all_approved(g_approvals)}}",
      "steps": [
        {
          "id": "create_io",
          "agent": "sap_integrator",
          "inputs": { "capex_data": "{{context.proposal_data}}" }
        },
        {
          "id": "generate_letter",
          "agent": "document_generator",
          "inputs": {
            "proposal": "{{context.proposal_data}}",
            "approvals": "{{g_approvals.outputs}}",
            "io_number": "{{steps.create_io.outputs.io_number}}"
          }
        }
      ]
    }
  ]
}
```

## Key Insights

### 1. Domain Agnostic Core
The same workflow engine handles:
- Document processing
- Customer support
- Data pipelines
- DevOps automation
- Financial approvals

### 2. Agent Reusability
Common agents used across domains:
- AI agents (GPT-4, Claude) for various purposes
- Validation agents with different rule engines
- Integration agents for different systems
- Storage agents for various backends

### 3. Flexible Execution Patterns
- **Parallel**: Quality checks run simultaneously
- **Sequential**: Build after validation passes
- **Conditional**: Rollback only if health check fails
- **Dynamic**: Executive approval only for high amounts

### 4. No Hardcoded Business Logic
Business logic lives in:
- Agent configurations
- Workflow definitions
- Rule engines
- Not in the core platform

This generic approach allows the same platform to power any type of workflow across any domain!