# Approval Matrix Setup Guide

**Purpose:** Create approval matrices before testing proposals  
**Required:** At least one approval matrix for CapEx proposals

---

## 🎯 Quick Setup - Default Approval Matrix

### Option 1: Via UI (Recommended)

**Navigate to:**
```
Settings → Finance → Approval Matrices → Create New
```

**Or direct URL:**
```
http://localhost:3000/[your-slug]/finance/settings/approval-matrices
```

---

### Option 2: Via SQL (Quick)

**Run this SQL to create a basic approval matrix:**

```sql
-- 1. Get your account_id, workspace_id, playbook_id first
SELECT id as account_id FROM accounts LIMIT 1;
SELECT id as workspace_id FROM workspaces LIMIT 1;
SELECT id as playbook_id FROM playbooks WHERE name LIKE '%CapEx%' LIMIT 1;

-- 2. Create approval matrix with cross-util support
INSERT INTO approval_matrices (
    id,
    account_id,
    workspace_id,
    playbook_id,
    name,
    description,
    conditions,
    approval_levels,
    priority,
    is_active,
    created_at,
    updated_at
) VALUES (
    gen_random_uuid(),
    '[your-account-id]',
    '[your-workspace-id]',
    '[your-playbook-id]',
    'Default CapEx Approval (0-1000L)',
    'Standard approval matrix for CapEx proposals up to 1000L',
    '{"amount_min": 0, "amount_max": 100000000, "is_budgeted": true}'::jsonb,
    '[
        {
            "level": 1,
            "business_role_code": "HOD",
            "sla_hours": 24,
            "can_delegate": true,
            "applies_to": "both"
        },
        {
            "level": 2,
            "business_role_code": "VP",
            "sla_hours": 48,
            "can_delegate": true,
            "applies_to": "both",
            "amount_min": 500000,
            "cross_util_min_amount": 500000
        },
        {
            "level": 3,
            "business_role_code": "EVP",
            "sla_hours": 72,
            "can_delegate": false,
            "applies_to": "both",
            "amount_min": 1000000,
            "cross_util_min_amount": 1000000
        },
        {
            "level": 4,
            "business_role_code": "DEPUTY_CEO",
            "sla_hours": 96,
            "can_delegate": false,
            "applies_to": "both",
            "amount_min": 1500000,
            "cross_util_min_amount": 1500000
        },
        {
            "level": 5,
            "business_role_code": "CEO",
            "sla_hours": 120,
            "can_delegate": false,
            "applies_to": "both",
            "amount_min": 2000000,
            "cross_util_min_amount": 2000000
        }
    ]'::jsonb,
    100,
    true,
    NOW(),
    NOW()
);
```

---

### Option 3: Via Python Script (Most Reliable)

Create this script:

```python
# scripts/setup_approval_matrix.py

import asyncio
from uuid import uuid4
from sqlalchemy import select
from core_platform.db.session_maker import get_async_session_maker
from core_platform.entities.finance.capex.approval_matrix import ApprovalMatrix
from core_platform.entities.core.account import Account
from core_platform.entities.core.workspace import Workspace
from core_platform.entities.playbook import Playbook

async def create_default_approval_matrix():
    SessionLocal = get_async_session_maker()
    async with SessionLocal() as session:
        # Get IDs
        account = (await session.execute(select(Account).limit(1))).scalar_one()
        workspace = (await session.execute(select(Workspace).limit(1))).scalar_one()
        playbook = (await session.execute(
            select(Playbook).where(Playbook.name.like('%CapEx%')).limit(1)
        )).scalar_one_or_none()
        
        if not playbook:
            print("❌ No CapEx playbook found!")
            return
        
        # Create approval matrix
        matrix = ApprovalMatrix(
            id=uuid4(),
            account_id=account.id,
            workspace_id=workspace.id,
            playbook_id=playbook.id,
            name="Default CapEx Approval (All Amounts)",
            description="Standard approval matrix for all CapEx proposals with cross-util support",
            conditions={
                "amount_min": 0,
                "amount_max": None,  # Unlimited
                "is_budgeted": True
            },
            approval_levels=[
                {
                    "level": 1,
                    "business_role_code": "HOD",
                    "sla_hours": 24,
                    "can_delegate": True,
                    "applies_to": "both",  # Both proposal and cross-util
                    "amount_min": 0
                },
                {
                    "level": 2,
                    "business_role_code": "VP",
                    "sla_hours": 48,
                    "can_delegate": True,
                    "applies_to": "both",
                    "amount_min": 500000,  # 5L in paise (if using paise)
                    "cross_util_min_amount": 500000  # Same threshold for cross-util
                },
                {
                    "level": 3,
                    "business_role_code": "EVP",
                    "sla_hours": 72,
                    "can_delegate": False,
                    "applies_to": "both",
                    "amount_min": 1000000,  # 10L
                    "cross_util_min_amount": 1000000
                },
                {
                    "level": 4,
                    "business_role_code": "DEPUTY_CEO",
                    "sla_hours": 96,
                    "can_delegate": False,
                    "applies_to": "both",
                    "amount_min": 1500000,  # 15L
                    "cross_util_min_amount": 1500000
                },
                {
                    "level": 5,
                    "business_role_code": "CEO",
                    "sla_hours": 120,
                    "can_delegate": False,
                    "applies_to": "both",
                    "amount_min": 2000000,  # 20L
                    "cross_util_min_amount": 2000000
                }
            ],
            priority=100,
            is_active=True,
            created_by=account.id,
            updated_by=account.id
        )
        
        session.add(matrix)
        await session.commit()
        
        print("✅ Approval matrix created successfully!")
        print(f"   ID: {matrix.id}")
        print(f"   Name: {matrix.name}")
        print(f"   Levels: {len(matrix.approval_levels)}")

if __name__ == "__main__":
    asyncio.run(create_default_approval_matrix())
```

**Run it:**
```bash
cd /Users/sudha/GMR/CapEX/synteraiq-engine
python scripts/setup_approval_matrix.py
```

---

## 🎯 Verify Approval Matrix Exists

**SQL Check:**
```sql
SELECT 
    id,
    name,
    priority,
    is_active,
    jsonb_array_length(approval_levels) as level_count
FROM approval_matrices
WHERE is_active = true
ORDER BY priority DESC;
```

**Should see:** At least 1 active approval matrix

---

## 💡 Quick Test Matrix

If you just want to test quickly, create a simple one:

```sql
INSERT INTO approval_matrices (
    id, account_id, workspace_id, playbook_id,
    name, conditions, approval_levels, priority, is_active,
    created_at, updated_at
) 
SELECT 
    gen_random_uuid(),
    a.id,
    w.id,
    p.id,
    'Test Matrix - All Proposals',
    '{"amount_min": 0}'::jsonb,
    '[{"level": 1, "business_role_code": "HOD", "applies_to": "both"}]'::jsonb,
    100,
    true,
    NOW(),
    NOW()
FROM accounts a
CROSS JOIN workspaces w
CROSS JOIN playbooks p
WHERE p.name LIKE '%CapEx%'
LIMIT 1;
```

---

**Do you want me to:**
1. Create the Python script for you?
2. Give you the exact SQL with your IDs?
3. Guide you through UI creation?

**Which approach works best?** 🎯
