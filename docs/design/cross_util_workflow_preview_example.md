# Cross-Util Workflow Preview Examples

**Purpose**: Show what initiator sees at different stages

---

## Preview 1: At Initiation (User Just Submitted)

**Context**:
- Proposal: ₹100L
- Budget available: ₹70L
- Shortfall: ₹30L
- User selected:
  - Project A (HR): ₹15L
  - Project B (Finance): ₹15L

```json
{
  "request_id": "req_123",
  "proposal_amount": "₹100L",
  "budget_available": "₹70L",
  "shortfall_amount": "₹30L",
  "status": "pending_initiator_hod",

  "workflow_preview": {
    "total_estimated_steps": 7,
    "estimated_duration": "7-14 business days",

    "steps": [
      {
        "step_number": 1,
        "step_type": "submission",
        "step_name": "Your Submission",
        "status": "completed",
        "completed_at": "2025-11-07T10:30:00Z",
        "completed_by": "You"
      },

      {
        "step_number": 2,
        "step_type": "approval",
        "step_name": "Initiator HOD Approval",
        "status": "pending",
        "approver_role": "HOD",
        "approver_name": "Ramesh Kumar (IT HOD)",
        "approver_email": "ramesh.kumar@company.com",
        "description": "Your HOD will review the selected donor projects and amounts. They can edit the allocations if needed.",
        "can_edit_amounts": true,
        "sla_hours": 48
      },

      {
        "step_number": 3,
        "step_type": "notification",
        "step_name": "SPG Notification",
        "status": "pending",
        "description": "SPG will be notified about this cross-utilization request",
        "note": "SPG may need to allocate additional budget if HOD's allocation is less than required"
      },

      {
        "step_number": 4,
        "step_type": "conditional_approval",
        "step_name": "SPG Budget Allocation",
        "status": "pending",
        "conditional": true,
        "condition_description": "This step will only execute if HOD allocates less than ₹30L",
        "approver_role": "SPG",
        "approver_name": "To be determined",
        "description": "SPG will select additional projects to cover any remaining shortfall"
      },

      {
        "step_number": 5,
        "step_type": "parallel_approvals",
        "step_name": "Donor HOD Approvals",
        "status": "pending",
        "description": "Each donor project's HOD must approve releasing their budget",
        "note": "Exact approvers will be determined after Step 2",
        "parallel_execution": true,
        "estimated_substeps": [
          {
            "substep_name": "HR HOD Approval",
            "approver_role": "HOD",
            "estimated_approver": "HR Department HOD",
            "amount": "₹15L",
            "projects": ["Project A"]
          },
          {
            "substep_name": "Finance HOD Approval",
            "approver_role": "HOD",
            "estimated_approver": "Finance Department HOD",
            "amount": "₹15L",
            "projects": ["Project B"]
          }
        ],
        "sla_hours": 72
      },

      {
        "step_number": 6,
        "step_type": "approval",
        "step_name": "Senior Leadership Approval (Cross-Util)",
        "status": "pending",
        "approver_role": "Dy. CEO",
        "approver_name": "To be determined",
        "description": "Senior approval required for cross-utilization amount >15L and ≤20L",
        "approval_reason": "Cross-util amount: ₹30L requires Dy. CEO approval",
        "amount_threshold": {
          "min": "₹15L",
          "max": "₹20L",
          "actual": "₹30L",
          "required_role": "Dy. CEO"
        },
        "note": "This is for cross-utilization approval only. Standard proposal approvals will follow after this."
      },

      {
        "step_number": 7,
        "step_type": "approval_chain",
        "step_name": "Standard Proposal Approval Chain",
        "status": "pending",
        "description": "Continue with regular proposal approvals as per approval matrix",
        "estimated_approvals": [
          "CFO (Proposal >50L)",
          "CEO (Proposal >50L)"
        ],
        "note": "These approvals are for the main proposal (₹100L), not the cross-utilization"
      }
    ],

    "important_notes": [
      "SPG will be notified about this request immediately",
      "Donor HOD approval steps will be finalized after your HOD reviews",
      "If any donor HOD rejects, the entire cross-utilization request will be cancelled",
      "Senior leadership approval (Dy. CEO) is required because cross-util amount (₹30L) exceeds ₹15L"
    ]
  }
}
```

---

## Preview 2: After Initiator HOD Approves (Scenario A: Full Allocation)

**Context**:
- Initiator HOD approved without changes
- Total allocated: ₹30L (matches shortfall exactly)
- No SPG step needed

```json
{
  "request_id": "req_123",
  "status": "pending_donor_hod_approval",

  "workflow_preview": {
    "total_steps": 7,
    "current_step": 3,

    "steps": [
      {
        "step_number": 1,
        "status": "completed",
        "completed_at": "2025-11-07T10:30:00Z"
      },

      {
        "step_number": 2,
        "step_name": "Initiator HOD Approval",
        "status": "completed",
        "completed_at": "2025-11-07T14:00:00Z",
        "completed_by": "Ramesh Kumar (IT HOD)",
        "decision": "Approved",
        "comments": "Allocation looks good, proceeding with selected projects",
        "allocations_confirmed": [
          {
            "project": "Project A (HR)",
            "amount": "₹15L",
            "donor_hod": "Suresh Menon"
          },
          {
            "project": "Project B (Finance)",
            "amount": "₹15L",
            "donor_hod": "Priya Sharma"
          }
        ]
      },

      {
        "step_number": 3,
        "step_name": "SPG Notification",
        "status": "completed",
        "completed_at": "2025-11-07T14:01:00Z",
        "notification_sent_to": "spg@company.com"
      },

      {
        "step_number": 4,
        "step_name": "SPG Budget Allocation",
        "status": "skipped",
        "skip_reason": "HOD allocated full amount (₹30L), SPG allocation not needed"
      },

      {
        "step_number": 5,
        "step_name": "Donor HOD Approvals",
        "status": "in_progress",
        "parallel_execution": true,
        "substeps": [
          {
            "substep_id": "donor_hod_1",
            "approver_name": "Suresh Menon",
            "approver_role": "HOD - HR Department",
            "approver_email": "suresh.menon@company.com",
            "amount": "₹15L",
            "projects": ["Project A"],
            "status": "pending",
            "notified_at": "2025-11-07T14:02:00Z",
            "sla_due": "2025-11-10T14:02:00Z"
          },
          {
            "substep_id": "donor_hod_2",
            "approver_name": "Priya Sharma",
            "approver_role": "HOD - Finance Department",
            "approver_email": "priya.sharma@company.com",
            "amount": "₹15L",
            "projects": ["Project B"],
            "status": "pending",
            "notified_at": "2025-11-07T14:02:00Z",
            "sla_due": "2025-11-10T14:02:00Z"
          }
        ],
        "progress": "0 of 2 approved"
      },

      {
        "step_number": 6,
        "step_name": "Senior Leadership Approval (Cross-Util)",
        "status": "pending",
        "approver_role": "Dy. CEO",
        "will_activate_after": "All donor HODs approve"
      },

      {
        "step_number": 7,
        "step_name": "Standard Proposal Approval Chain",
        "status": "pending",
        "will_activate_after": "Cross-util approvals complete"
      }
    ]
  }
}
```

---

## Preview 3: After Initiator HOD Approves (Scenario B: Partial Allocation)

**Context**:
- Initiator HOD reduced amounts
- Total allocated: ₹20L (shortfall ₹10L remains)
- SPG step activated

```json
{
  "request_id": "req_123",
  "status": "pending_spg_allocation",

  "workflow_preview": {
    "total_steps": 7,
    "current_step": 4,

    "steps": [
      {
        "step_number": 1,
        "status": "completed"
      },

      {
        "step_number": 2,
        "step_name": "Initiator HOD Approval",
        "status": "completed",
        "completed_at": "2025-11-07T14:00:00Z",
        "completed_by": "Ramesh Kumar (IT HOD)",
        "decision": "Approved with modifications",
        "comments": "Reduced amounts from Project A to minimize impact",
        "allocations_confirmed": [
          {
            "project": "Project A (HR)",
            "original_amount": "₹15L",
            "revised_amount": "₹10L",
            "donor_hod": "Suresh Menon"
          },
          {
            "project": "Project B (Finance)",
            "amount": "₹10L",
            "donor_hod": "Priya Sharma"
          }
        ],
        "total_allocated": "₹20L",
        "shortfall_remaining": "₹10L"
      },

      {
        "step_number": 3,
        "step_name": "SPG Notification",
        "status": "completed"
      },

      {
        "step_number": 4,
        "step_name": "SPG Budget Allocation",
        "status": "in_progress",
        "approver_name": "Manish Agarwal (SPG SPOC)",
        "approver_email": "manish.agarwal@company.com",
        "description": "SPG needs to allocate remaining ₹10L from other departments/projects",
        "shortfall_to_cover": "₹10L",
        "notified_at": "2025-11-07T14:01:00Z",
        "sla_due": "2025-11-21T14:01:00Z"
      },

      {
        "step_number": 5,
        "step_name": "Donor HOD Approvals",
        "status": "pending",
        "note": "Will include HODs for projects selected by both Initiator HOD and SPG",
        "partial_allocations_known": [
          {
            "approver": "Suresh Menon (HR HOD)",
            "amount": "₹10L"
          },
          {
            "approver": "Priya Sharma (Finance HOD)",
            "amount": "₹10L"
          }
        ],
        "additional_approvals_pending": "SPG selection"
      },

      {
        "step_number": 6,
        "status": "pending"
      },

      {
        "step_number": 7,
        "status": "pending"
      }
    ]
  }
}
```

---

## Preview 4: After SPG Allocates

**Context**:
- SPG allocated ₹10L from 2 more projects
- Now have 4 donor HODs total

```json
{
  "request_id": "req_123",
  "status": "pending_donor_hod_approval",

  "workflow_preview": {
    "current_step": 5,

    "steps": [
      {
        "step_number": 4,
        "step_name": "SPG Budget Allocation",
        "status": "completed",
        "completed_at": "2025-11-08T10:00:00Z",
        "completed_by": "Manish Agarwal (SPG SPOC)",
        "allocations_added": [
          {
            "project": "Project C (Operations)",
            "amount": "₹5L",
            "donor_hod": "Rajesh Patel"
          },
          {
            "project": "Project D (Marketing)",
            "amount": "₹5L",
            "donor_hod": "Anjali Desai"
          }
        ],
        "total_allocated_by_spg": "₹10L",
        "grand_total": "₹30L"
      },

      {
        "step_number": 5,
        "step_name": "Donor HOD Approvals",
        "status": "in_progress",
        "substeps": [
          {
            "approver_name": "Suresh Menon (HR HOD)",
            "amount": "₹10L",
            "status": "pending",
            "source": "Initiator HOD selection"
          },
          {
            "approver_name": "Priya Sharma (Finance HOD)",
            "amount": "₹10L",
            "status": "pending",
            "source": "Initiator HOD selection"
          },
          {
            "approver_name": "Rajesh Patel (Operations HOD)",
            "amount": "₹5L",
            "status": "pending",
            "source": "SPG allocation"
          },
          {
            "approver_name": "Anjali Desai (Marketing HOD)",
            "amount": "₹5L",
            "status": "pending",
            "source": "SPG allocation"
          }
        ],
        "progress": "0 of 4 approved",
        "note": "All 4 approvals happen in parallel"
      }
    ]
  }
}
```

---

## Preview 5: Senior Leadership Approval Step Detail

**Context**: After all donor HODs approve, determining which senior approves

```json
{
  "step_number": 6,
  "step_name": "Senior Leadership Approval (Cross-Utilization)",
  "status": "in_progress",
  "approval_tier": "cross_util_senior",

  "amount_based_routing": {
    "cross_util_amount": "₹30L",
    "thresholds": [
      {
        "min": "₹5L",
        "max": "₹10L",
        "role": "VP",
        "status": "exceeded"
      },
      {
        "min": "₹10L",
        "max": "₹15L",
        "role": "EVP",
        "status": "exceeded"
      },
      {
        "min": "₹15L",
        "max": "₹20L",
        "role": "Dy. CEO",
        "status": "exceeded"
      },
      {
        "min": "₹20L",
        "max": null,
        "role": "CEO",
        "status": "matched",
        "selected": true
      }
    ]
  },

  "approver_name": "Vikram Singh (CEO)",
  "approver_email": "vikram.singh@company.com",
  "approval_purpose": "Final approval for cross-utilization of ₹30L across departments",
  "description": "CEO approval required because cross-utilization amount exceeds ₹20L",

  "context_for_approver": {
    "proposal_amount": "₹100L",
    "budget_available": "₹70L",
    "cross_util_amount": "₹30L",
    "donor_departments": ["HR", "Finance", "Operations", "Marketing"],
    "total_donor_hods_approved": 4,
    "initiator_department": "IT",
    "business_justification": "Critical infrastructure upgrade required for Q4 targets"
  }
}
```

---

## Key Insights for Implementation

### 1. Preview Must Show at Initiation

User sees immediately:
- ✅ All expected steps
- ✅ Estimated approvers (where known)
- ✅ "TBD" for dynamic parts
- ✅ Senior approval based on shortfall amount
- ✅ Then standard approval chain

### 2. Preview Updates as Workflow Progresses

- After HOD approves → Donor HODs revealed
- After SPG allocates → More donor HODs added
- Senior approval tier calculated from total cross-util amount

### 3. Two Separate Approval Chains

**Chain 1: Cross-Utilization Approvals**
1. Initiator HOD
2. SPG (conditional)
3. Donor HODs (parallel, dynamic)
4. Senior Leadership (VP/EVP/Dy.CEO/CEO based on cross-util amount)

**Chain 2: Standard Proposal Approvals**
- Based on approval matrix for proposal amount
- Happens AFTER cross-util approvals complete

### 4. SPG Notification is Immediate

- SPG gets notified at Step 3 (always)
- SPG may or may not need to act (conditional on shortfall)
- SPG is kept in the loop throughout

---

## Implementation Priority

1. **Fix P0 bugs** → Make existing flow work
2. **Add preview generation** → Show this preview at initiation
3. **Implement dynamic donor HOD steps** → After HOD/SPG approves
4. **Add senior approval tier** → Based on cross-util amount
5. **Connect to standard approval chain** → Continue with proposal approvals

Total time: 2 days as planned ✅
