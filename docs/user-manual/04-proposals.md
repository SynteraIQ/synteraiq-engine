# Chapter 4: Creating & Managing Proposals

This chapter covers everything you need to know about CapEx proposals - from creation to approval.

---

## 4.1 Understanding Proposals

### What is a CapEx Proposal?

A CapEx (Capital Expenditure) proposal is a formal request to spend funds on assets that will provide long-term value, such as:
- Equipment and machinery
- Technology and software
- Buildings and infrastructure
- Vehicles and transportation

### Budgeted vs Unbudgeted Proposals

| Type | Description | When to Use |
|------|-------------|-------------|
| **Budgeted** | Linked to an approved AOP project | When funds are already allocated in the Annual Operating Plan |
| **Unbudgeted** | Standalone request without AOP link | For unexpected needs or projects not in the original plan |

> **Tip:** Budgeted proposals have faster approval since funds are pre-allocated. Unbudgeted proposals may require additional justification and cross-utilization.

### Proposal Lifecycle

[Screenshot: Proposal status flow diagram]

```
┌─────────┐     Submit      ┌──────────────────┐     Approve     ┌──────────┐
│  DRAFT  │ ───────────────>│ PENDING APPROVAL │ ───────────────>│ APPROVED │
└─────────┘                 └──────────────────┘                 └──────────┘
                                    │
                                    │ Reject
                                    ▼
                             ┌──────────┐     Revise      ┌─────────┐
                             │ REJECTED │ ───────────────>│  DRAFT  │
                             └──────────┘                 └─────────┘
```

| Status | Description | Actions Available |
|--------|-------------|-------------------|
| **Draft** | Initial creation, not yet submitted | Edit, Delete, Submit |
| **Pending Approval** | Submitted, awaiting approval | View only (locked) |
| **Approved** | All approval levels complete | View only (final) |
| **Rejected** | Declined by approver | Revise (returns to Draft) |
| **On Hold** | Temporarily paused | View only |
| **Cancelled** | Proposal cancelled | View only |
| **Withdrawn** | Withdrawn by submitter | View only |

---

## 4.2 Creating a New Proposal

### Starting a New Proposal

1. Click **"New Proposal"** from the Dashboard or Proposals page
2. You'll enter the proposal creation wizard

[Screenshot: New proposal button location]

### Step 1: Basic Information

[Screenshot: Create proposal form - step 1]

| Field | Required | Description |
|-------|----------|-------------|
| **Proposal Name** | Yes | Clear, descriptive title (e.g., "Server Room Cooling System Upgrade") |
| **Description** | Yes | Detailed explanation of what you're requesting |
| **Justification** | Yes | Business case - why is this expenditure necessary? |
| **Payback/ROI** | No | Expected return on investment or payback period |

**Tips for Writing a Good Justification:**
- Explain the business problem being solved
- Quantify benefits where possible (cost savings, efficiency gains)
- Mention risks of not proceeding
- Reference any compliance or regulatory requirements

### Step 2: Budget Details

[Screenshot: Budget details form]

| Field | Required | Description |
|-------|----------|-------------|
| **Category** | Yes | Select "Budgeted" or "Unbudgeted" |
| **AOP Project** | If Budgeted | Select the linked AOP project |
| **Amount** | Yes | Requested expenditure amount |
| **Currency** | Yes | Currency unit (Lacs, CR, USD, etc.) |
| **Fiscal Year** | Yes | Primary fiscal year for the expenditure |

**For Budgeted Proposals:**
1. Select **"Budgeted"** as category
2. Choose an AOP project from the dropdown
3. The system shows available budget for that project
4. Enter your requested amount (must not exceed available budget)

**For Unbudgeted Proposals:**
1. Select **"Unbudgeted"** as category
2. Select your department
3. Enter the requested amount
4. Provide additional justification for the unplanned expense

> **Note:** If your budgeted proposal amount exceeds available budget, you may need to use cross-utilization (see Section 4.6).

### Step 3: Additional Information

[Screenshot: Additional details form]

| Field | Required | Description |
|-------|----------|-------------|
| **Priority** | Yes | Low, Medium, High, or Critical |
| **Project Type** | No | Growth, Maintenance, Replacement, etc. |
| **Location** | No | Physical location or site |
| **Cost Breakdown** | No | CapEx/OpEx split by fiscal year |

**Priority Guidelines:**
| Priority | Use When |
|----------|----------|
| **Low** | Can wait, nice-to-have |
| **Medium** | Important but not urgent |
| **High** | Significant business impact, time-sensitive |
| **Critical** | Urgent, blocking operations, safety/compliance |

### Step 4: Attachments

[Screenshot: Attachments section]

You can upload supporting documents:
- Vendor quotes
- Technical specifications
- Business case documents
- ROI calculations
- Compliance certificates

**To upload attachments:**
1. Click **"Add Attachment"**
2. Select file(s) from your computer
3. Add a description for each file
4. Supported formats: PDF, DOC, DOCX, XLS, XLSX, PNG, JPG

> **Tip:** Include vendor quotes for amounts over ₹10 Lakhs to expedite approval.

---

## 4.3 Submitting a Proposal

### Pre-Submission Checklist

Before submitting, verify:
- [ ] All required fields are complete
- [ ] Amount is within available budget (for budgeted proposals)
- [ ] Justification clearly explains the business need
- [ ] Supporting documents are attached
- [ ] Correct AOP project is selected (if budgeted)

### Submitting for Approval

1. Review all entered information
2. Click **"Submit for Approval"**
3. Confirm the submission in the dialog

[Screenshot: Submit confirmation dialog]

### What Happens After Submission

1. **Proposal is Locked** - You can no longer edit it
2. **Budget is Reserved** - The requested amount is reserved against the AOP budget
3. **Workflow Starts** - The approval chain is determined based on amount and approval matrix
4. **Approvers Notified** - Assigned approvers receive notifications
5. **Status Changes** - Proposal moves to "Pending Approval"

> **Note:** The approval chain is determined automatically based on the proposal amount and your organization's approval matrix.

---

## 4.4 Managing Your Proposals

### Viewing the Proposals List

Navigate to **Proposals** in the main menu to see all proposals.

[Screenshot: Proposals list with filters]

### Filtering and Searching

Use filters to find specific proposals:

| Filter | Options |
|--------|---------|
| **Status** | Draft, Pending, Approved, Rejected, etc. |
| **Category** | Budgeted, Unbudgeted |
| **Priority** | Low, Medium, High, Critical |
| **Department** | Filter by department |
| **Date Range** | Filter by creation or submission date |
| **Search** | Search by name or proposal number |

### Understanding the List View

Each proposal row shows:
- **Proposal No.** - Unique identifier (e.g., CPX-2025-12-00001)
- **Name** - Proposal title
- **Amount** - Requested amount with currency
- **Status** - Current workflow status
- **Submitted** - Submission date (if submitted)
- **Actions** - Available actions based on status

### Viewing Proposal Details

Click on any proposal to view full details including:
- All entered information
- Attached documents
- Approval history and timeline
- Comments from approvers
- Budget impact summary

[Screenshot: Proposal detail page]

---

## 4.5 Editing & Revising Proposals

### When Can You Edit?

| Status | Can Edit? | Notes |
|--------|-----------|-------|
| Draft | ✅ Yes | Full editing allowed |
| Pending Approval | ❌ No | Proposal is locked |
| Approved | ❌ No | Final status |
| Rejected | ⚠️ Revise | Must click "Revise" first |
| On Hold | ❌ No | Waiting for action |

### Editing a Draft Proposal

1. Open the proposal from the list
2. Click **"Edit"**
3. Make your changes
4. Click **"Save"** to save as draft, or **"Submit"** to submit

### Revising a Rejected Proposal

When your proposal is rejected, you can revise and resubmit:

1. Open the rejected proposal
2. Review the rejection reason and approver comments
3. Click **"Revise"**
4. The proposal returns to **Draft** status
5. Make necessary changes addressing the feedback
6. Submit again

> **Tip:** Address all feedback from the approver before resubmitting to improve approval chances.

### Withdrawing a Proposal

You can withdraw a submitted proposal (before it's approved):

1. Open the proposal
2. Click **"Withdraw"**
3. Confirm the withdrawal
4. The reserved budget is released
5. Status changes to "Withdrawn"

> **Warning:** Withdrawn proposals cannot be resubmitted. You would need to create a new proposal.

---

## 4.6 Cross-Utilization

### What is Cross-Utilization?

Cross-utilization allows you to use budget from other AOP projects when your primary project has insufficient funds.

### When is Cross-Utilization Needed?

Cross-utilization is triggered when:
- Proposal amount exceeds available budget in the linked AOP project
- You need to pool budgets from multiple sources

### Types of Cross-Utilization

| Type | Description | Approval Required |
|------|-------------|-------------------|
| **Internal** | Transfer from other projects within your department | HOD approval |
| **External** | Transfer from projects in other departments | HOD + SPG approval |

### Creating a Cross-Utilization Request

[Screenshot: Cross-util selection]

1. When budget shortfall is detected, you'll see a cross-util prompt
2. Select **"Internal"** or **"External"** based on source
3. Choose donor project(s) with available budget
4. Specify amount to transfer from each
5. The system creates a cross-utilization request

### Cross-Utilization Workflow

```
Proposal Submitted (with shortfall)
        ↓
Cross-Util Request Created
        ↓
HOD Approval (donor department)
        ↓
SPG Approval (if external)
        ↓
Budget Transferred
        ↓
Main Proposal Approval Continues
```

> **Note:** Cross-utilization approvals happen before the main proposal approval chain.

### Selecting Donor Projects

When selecting projects to transfer budget from:
- Only projects with available budget are shown
- You can select multiple projects
- Specify amount from each project
- Total must cover your shortfall

[Screenshot: Donor project selection dialog]

---

## 4.7 Best Practices

### Writing Effective Proposals

1. **Be Specific** - Clearly describe what you're requesting and why
2. **Quantify Benefits** - Include expected ROI, cost savings, or efficiency gains
3. **Attach Evidence** - Include quotes, specifications, and supporting documents
4. **Choose Correct Priority** - Don't overstate priority; it affects credibility
5. **Link to AOP** - Use budgeted proposals when possible for faster approval

### Common Mistakes to Avoid

| Mistake | Impact | How to Avoid |
|---------|--------|--------------|
| Vague justification | Rejection or delays | Be specific about business need |
| Missing attachments | Additional questions | Include all relevant documents |
| Wrong AOP project | Budget issues | Verify project before linking |
| Incorrect amount | Requires revision | Double-check calculations |
| Wrong category | Workflow issues | Understand budgeted vs unbudgeted |

### Tracking Approval Progress

- Check the **proposal detail page** for current approval status
- View the **approval timeline** to see who has approved/is pending
- Look for **email notifications** on status changes
- Use the **Chat Assistant** to ask "What's the status of my proposals?"

---

## Summary

You should now be able to:
- ✅ Understand the difference between budgeted and unbudgeted proposals
- ✅ Create a new CapEx proposal with all required information
- ✅ Submit proposals for approval
- ✅ Manage, filter, and track your proposals
- ✅ Edit drafts and revise rejected proposals
- ✅ Use cross-utilization when budget is insufficient

---

[← Back to AOP Module](./03-aop-module.md) | [Next: Approvals →](./05-approvals.md)
