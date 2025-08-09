# CapEx Rule-Based Dynamic Workflow

## How It Works

```
Rules + Template → Definition → Execution

1. User submits CapEx proposal
2. System evaluates business rules based on:
   - Amount
   - Department  
   - Category
   - Region
3. Matching rules generate workflow definition
4. Workflow executes with dynamic steps
```

## Example Rules

### Rule 1: High Value IT Projects
```python
rule = CapexApprovalRule(
    rule_code="HIGH_VALUE_IT",
    name="High Value IT Projects",
    priority=10,  # High priority
    
    # Conditions
    conditions=[
        {"field": "amount", "operator": ">", "value": 100000},
        {"field": "department", "operator": "=", "value": "IT"}
    ],
    
    # Actions when matched
    actions=[
        {
            "type": "add_approver",
            "config": {
                "role": "cto",
                "step_name": "CTO Approval",
                "timeout_hours": 48
            }
        },
        {
            "type": "add_approver", 
            "config": {
                "role": "cfo",
                "step_name": "CFO Approval",
                "timeout_hours": 72
            }
        },
        {
            "type": "set_sla",
            "config": {"hours": 120}  # 5 days total
        }
    ]
)
```

### Rule 2: Emergency Purchases
```python
rule = CapexApprovalRule(
    rule_code="EMERGENCY",
    name="Emergency Purchases",
    priority=1,  # Highest priority
    
    conditions=[
        {"field": "category", "operator": "=", "value": "emergency"}
    ],
    
    actions=[
        {
            "type": "set_sla",
            "config": {"hours": 24}  # 24 hour SLA
        },
        {
            "type": "notify",
            "config": {
                "recipients": ["cfo@company.com", "coo@company.com"],
                "template": "emergency_capex"
            }
        }
    ]
)
```

### Rule 3: Regional Approvals
```python
rule = CapexApprovalRule(
    rule_code="APAC_REGION",
    name="APAC Regional Approval",
    priority=50,
    
    conditions=[
        {"field": "region", "operator": "=", "value": "APAC"},
        {"field": "amount", "operator": ">", "value": 50000}
    ],
    
    actions=[
        {
            "type": "route_to",
            "config": {
                "target": "apac-finance-team",
                "reason": "Regional approval required"
            }
        }
    ],
    
    # Add specific step group
    step_group_template={
        "id": "regional_approval",
        "name": "APAC Regional Approval",
        "steps": [
            {
                "id": "apac_finance_head",
                "name": "APAC Finance Head",
                "type": "approval",
                "agent": "human-in-loop",
                "config": {
                    "assignee": {"email": "apac-head@company.com"},
                    "timeout_hours": 48
                }
            }
        ]
    }
)
```

## Usage Example

```python
# 1. Create CapEx Proposal
proposal = CapexProposal(
    proposal_no="CPX-2024-001",
    title="New Data Center Equipment",
    amount=250000,
    department="IT",
    category="infrastructure",
    region="APAC"
)

# 2. Evaluate Rules & Generate Workflow
evaluator = CapexRuleEvaluator(session)

# Get the base template
template = await get_capex_template()

# Generate workflow definition from rules
definition = await evaluator.generate_workflow_definition(
    template_id=template.id,
    proposal_data={
        "proposal_number": proposal.proposal_no,
        "amount": proposal.amount,
        "department": proposal.department,
        "category": proposal.category,
        "region": proposal.region
    },
    account_id=account_id,
    user_id=current_user.id
)

# 3. Generated Workflow Will Include:
# - Manager approval (base template)
# - CTO approval (HIGH_VALUE_IT rule)
# - CFO approval (HIGH_VALUE_IT rule)
# - APAC Finance Head approval (APAC_REGION rule)
# - 5-day SLA (HIGH_VALUE_IT rule)
# - Regional routing (APAC_REGION rule)

# 4. Start Workflow Execution
workflow_run = await workflow_service.start_run(
    definition_id=definition.id,
    target_type="CapexProposal",
    target_id=proposal.id,
    context={
        "proposal_id": proposal.id,
        "amount": proposal.amount,
        "rules_applied": definition.metadata["rules_applied"]
    }
)
```

## Dynamic Workflow Structure

The generated workflow for the above example:

```json
{
  "step_groups": [
    {
      "id": "initial_approval",
      "name": "Initial Approval",
      "steps": [
        {
          "id": "routing_apac-finance-team",
          "name": "Route to apac-finance-team",
          "type": "assignment",
          "agent": "router"
        },
        {
          "id": "manager_approval",
          "name": "Manager Approval",
          "type": "approval",
          "agent": "human-in-loop"
        }
      ]
    },
    {
      "id": "regional_approval",
      "name": "APAC Regional Approval",
      "steps": [
        {
          "id": "apac_finance_head",
          "name": "APAC Finance Head",
          "type": "approval",
          "agent": "human-in-loop",
          "config": {
            "assignee": {"email": "apac-head@company.com"},
            "timeout_hours": 48
          }
        }
      ]
    },
    {
      "id": "executive_approvals",
      "name": "Executive Approvals",
      "steps": [
        {
          "id": "approval_cto",
          "name": "CTO Approval",
          "type": "approval",
          "agent": "human-in-loop",
          "config": {
            "assignee": {"role": "cto"},
            "timeout_hours": 48
          }
        },
        {
          "id": "approval_cfo",
          "name": "CFO Approval",
          "type": "approval",
          "agent": "human-in-loop",
          "config": {
            "assignee": {"role": "cfo"},
            "timeout_hours": 72
          }
        }
      ]
    }
  ],
  "sla_hours": 120,
  "metadata": {
    "rules_applied": ["APAC_REGION", "HIGH_VALUE_IT"],
    "base_template": "capex-approval-template"
  }
}
```

## Benefits

1. **Dynamic Workflows**: Each proposal gets a custom workflow
2. **Business Logic in Rules**: Easy to modify without code changes
3. **Audit Trail**: Track which rules were applied
4. **Flexible Routing**: Route to right people based on context
5. **SLA Management**: Dynamic timeouts based on urgency
6. **Scalable**: Add new rules without changing core logic

## Rule Management

```python
# Create a new rule
rule = CapexApprovalRule(
    rule_code="BUDGET_EXCEEDED",
    name="Budget Exceeded Rule",
    conditions=[
        {"field": "amount", "operator": ">", "value": "budget_remaining"}
    ],
    actions=[
        {
            "type": "add_approver",
            "config": {"role": "budget_controller"}
        },
        {
            "type": "require_attachment",
            "config": {
                "type": "budget_justification",
                "description": "Budget overflow justification required"
            }
        }
    ]
)

# Version a rule (immutable)
updated_rule = rule.create_new_version("1.1.0", "Added CFO for amounts > 200k")
updated_rule.conditions.append(
    {"field": "amount", "operator": ">", "value": 200000}
)
updated_rule.publish(user_id)

# Query active rules
active_rules = session.query(CapexApprovalRule).filter_by(
    account_id=account_id,
    is_active=True,
    is_current=True
).order_by(CapexApprovalRule.priority).all()
```

## Testing Rules

```python
# Test rule evaluation without creating workflow
test_data = {
    "amount": 150000,
    "department": "IT",
    "category": "software"
}

matched_rules, config = await evaluator.evaluate_proposal(
    test_data, account_id
)

print(f"Matched {len(matched_rules)} rules:")
for rule in matched_rules:
    print(f"  - {rule.rule_code}: {rule.name}")
    
print(f"Generated config: {config}")
```