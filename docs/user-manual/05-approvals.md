# Chapter 5: Approval Workflows

This chapter covers how approval workflows work and how to take action on proposals assigned to you for approval.

---

## 5.1 Understanding Approval Workflows

### How Approvals Work

When a proposal is submitted, the system automatically:
1. Determines required approval levels based on the amount
2. Identifies approvers from business role assignments
3. Creates an approval chain with defined sequence
4. Notifies the first-level approver

[Screenshot: Approval chain diagram]

### Approval Levels

Approval levels are determined by the **Approval Matrix** configured by your administrator:

| Amount Range | Typical Levels | Example Approvers |
|--------------|----------------|-------------------|
| ₹0 - ₹10 Lakhs | 1 Level | HOD |
| ₹10 - ₹50 Lakhs | 2 Levels | HOD → GM |
| ₹50 - ₹100 Lakhs | 3 Levels | HOD → GM → VP |
| ₹100+ Lakhs | 4 Levels | HOD → GM → VP → CEO |

> **Note:** Your organization's approval matrix may differ. Contact your administrator for specific thresholds.

### Sequential Approval

Approvals proceed **sequentially**:
1. Level 1 approver must approve first
2. Then Level 2 approver is notified
3. Process continues until all levels approve
4. If any level rejects, the proposal is rejected

### SLA (Service Level Agreement)

Each approval level has an SLA time (typically 72 hours):
- Approvers should respond within the SLA
- Overdue approvals are highlighted in the system
- Escalation may occur for significantly overdue items

---

## 5.2 Viewing Pending Approvals

### Accessing Your Approvals

Navigate to **Approvals** in the main menu or click the "Pending Approvals" widget on the Dashboard.

[Screenshot: Approvals list]

### Understanding the Approvals List

The list shows proposals waiting for your action:

| Column | Description |
|--------|-------------|
| **Proposal No.** | Unique identifier |
| **Name** | Proposal title |
| **Submitter** | Person who submitted |
| **Department** | Originating department |
| **Amount** | Requested amount |
| **Submitted** | When it was submitted |
| **Due By** | SLA deadline for your decision |
| **Priority** | Urgency level |

### Filtering Your Approvals

| Filter | Purpose |
|--------|---------|
| **My Approvals** | Only show items assigned to you |
| **All Pending** | All pending approvals in your scope |
| **Category** | Budgeted or Unbudgeted |
| **Priority** | Filter by urgency |
| **Overdue** | Show only SLA-breached items |

### Approval Priority Indicators

| Indicator | Meaning |
|-----------|---------|
| 🔴 **Critical** | Requires immediate attention |
| 🟠 **High** | Important, should be addressed soon |
| 🟡 **Medium** | Standard priority |
| ⚪ **Low** | Can wait, no urgency |
| ⏰ **Overdue** | Past SLA deadline |

---

## 5.3 Reviewing Proposal Details

Before taking action, review the proposal thoroughly:

### Proposal Summary

[Screenshot: Proposal summary for approver]

Key information to review:
- **Justification** - Why is this expenditure needed?
- **Amount** - Is it reasonable for the request?
- **Budget Impact** - How does it affect available budget?
- **AOP Linkage** - Is it properly linked to budgeted projects?

### Attachments Review

Check supporting documents:
- Vendor quotes
- Technical specifications
- Business case documents
- Previous correspondence

### Budget Impact Analysis

For budgeted proposals, review:
- **AOP Project** - Which project is funding this?
- **Available Budget** - Is sufficient budget available?
- **Reserved Amount** - What's already reserved by pending proposals?
- **Remaining After Approval** - What will be left?

### Approval History

View previous approvals (if not first level):
- Who approved at previous levels
- When they approved
- Any comments they added

[Screenshot: Approval history timeline]

---

## 5.4 Taking Action on Approvals

### Available Actions

[Screenshot: Approval action buttons]

| Action | Result | When to Use |
|--------|--------|-------------|
| **Approve** | Moves to next level or final approval | Request is justified and within policy |
| **Reject** | Declines the proposal | Request doesn't meet criteria |
| **Request Changes** | Returns for revision | Need more info or modifications |
| **Delegate** | Assign to another person | You're not the right approver |
| **Hold** | Pause the workflow | Waiting for external input |

### Approving a Proposal

1. Click **"Approve"**
2. Optionally add comments (recommended)
3. Confirm the approval

[Screenshot: Approve dialog]

**Example approval comments:**
- "Approved. Good business case with clear ROI."
- "Approved. Please ensure vendor delivery by Q2."
- "Approved per departmental budget allocation."

### Rejecting a Proposal

1. Click **"Reject"**
2. **Provide a reason** (required) - Be specific and constructive
3. Confirm the rejection

[Screenshot: Reject dialog with reason field]

**Example rejection reasons:**
- "Amount exceeds available budget. Please revise to ₹45L or provide cross-util source."
- "Insufficient justification. Please provide ROI analysis."
- "This expense should be categorized as OpEx, not CapEx."

> **Tip:** Provide clear feedback so the submitter knows how to revise and resubmit successfully.

### Requesting Changes

Instead of rejecting, you can request changes:
1. Click **"Request Changes"**
2. Specify what changes are needed
3. The submitter receives notification to update

**Use this when:**
- Minor clarifications are needed
- Documentation is incomplete
- Small adjustments would make it approvable

### Delegating an Approval

If you're not the right person to approve:
1. Click **"Delegate"**
2. Search for and select the appropriate person
3. Add a note explaining why you're delegating
4. Confirm the delegation

[Screenshot: Delegate dialog with user search]

**When to delegate:**
- You're on leave and someone is covering for you
- The proposal is outside your area of expertise
- Another manager is more appropriate for this decision

### Putting on Hold

To temporarily pause the approval:
1. Click **"Hold"**
2. Provide reason for holding
3. The workflow pauses until released

**When to use hold:**
- Waiting for budget clarification
- Need to discuss with finance team
- External dependency not yet resolved

To release from hold:
1. Open the held approval
2. Click **"Resume"**
3. Workflow continues from where it paused

---

## 5.5 Approval Notifications

### Notification Types

You'll receive notifications for:

| Event | Notification |
|-------|-------------|
| New approval assigned | "Approval Required: [Proposal Name]" |
| Reminder (near SLA) | "Reminder: Approval pending for [Proposal Name]" |
| Approval delegated to you | "Approval delegated: [Proposal Name]" |
| Proposal approved (submitter) | "Your proposal has been approved" |
| Proposal rejected (submitter) | "Your proposal has been rejected" |

### Email Notifications

[Screenshot: Email notification example]

Email notifications include:
- Proposal summary
- Direct link to approve/view
- Deadline information
- Quick action buttons (if supported)

### In-App Notifications

[Screenshot: Notification center]

Access the notification center:
1. Click the bell icon in the top navigation
2. View unread notifications
3. Click to navigate to the relevant item
4. Mark as read or dismiss

### Configuring Notifications

To adjust your notification preferences:
1. Go to **Settings > Notifications**
2. Enable/disable notification types
3. Choose delivery channels (email, in-app, Teams)
4. Set frequency preferences

---

## 5.6 Tracking Approval History

### Viewing the Approval Timeline

Each proposal has an approval timeline showing:
- All approval levels
- Who approved/rejected at each level
- Timestamps of decisions
- Comments from approvers

[Screenshot: Approval history timeline]

### Understanding the Timeline

| Icon | Meaning |
|------|---------|
| ✅ Green check | Approved |
| ❌ Red X | Rejected |
| ⏳ Hourglass | Pending/Waiting |
| 👤 User icon | Current approver |
| 📝 Note icon | Has comments |

### Audit Trail

For compliance purposes, the system maintains a complete audit trail:
- Who took what action
- When the action was taken
- Comments and reasons provided
- Any changes to assignments

---

## 5.7 Bulk Approval Actions

### Approving Multiple Proposals

For efficiency, you can approve multiple proposals at once:

1. Select proposals using checkboxes
2. Click **"Bulk Approve"**
3. Add a common comment (optional)
4. Confirm the bulk action

[Screenshot: Bulk approval selection]

> **Note:** Bulk approval is only available for proposals that don't require individual review (e.g., low-value, standard requests).

### Filtering for Bulk Actions

Use filters to group similar proposals:
- Same category
- Same department
- Similar amounts
- Same priority level

---

## 5.8 Approval Best Practices

### For Timely Processing

1. **Check daily** - Review pending approvals at least once per day
2. **Act on urgent items first** - Prioritize critical and overdue items
3. **Delegate when away** - Assign a backup before planned absences
4. **Use SLA tracking** - Monitor approaching deadlines

### For Quality Decisions

1. **Review thoroughly** - Don't approve without reading justification
2. **Check attachments** - Verify quotes and supporting documents
3. **Consider budget impact** - Understand the financial implications
4. **Add meaningful comments** - Help submitters understand your decision

### Common Scenarios

| Scenario | Recommended Action |
|----------|-------------------|
| Request is clear, justified, within budget | Approve with positive comment |
| Amount seems high | Request vendor quote comparison |
| Justification unclear | Request changes with specific questions |
| Outside your authority | Delegate to appropriate person |
| Need more time to decide | Put on hold with explanation |
| Doesn't meet policy | Reject with clear explanation |

---

## 5.9 Cross-Utilization Approvals

### What Are Cross-Util Approvals?

When proposals need budget from other sources, cross-utilization requests require separate approval:

| Cross-Util Type | Approvers |
|-----------------|-----------|
| **Internal** (same department) | HOD of donor department |
| **External** (different department) | HOD + SPG (Steering Planning Group) |

### Reviewing Cross-Util Requests

When approving cross-utilization:
1. Review the budget shortfall amount
2. Verify donor project has sufficient funds
3. Assess impact on donor project's objectives
4. Consider organizational priorities

[Screenshot: Cross-util approval view]

### Approving Budget Transfer

1. Review the cross-utilization request
2. Verify donor project details
3. Click **"Approve Transfer"**
4. The budget is transferred and main proposal workflow continues

> **Note:** Cross-utilization must be approved before the main proposal can proceed.

---

## Summary

You should now be able to:
- ✅ Understand how multi-level approval workflows operate
- ✅ View and filter your pending approvals
- ✅ Review proposals thoroughly before taking action
- ✅ Approve, reject, delegate, or hold proposals appropriately
- ✅ Manage your notification preferences
- ✅ Track approval history and timelines
- ✅ Handle cross-utilization approval requests

---

[← Back to Proposals](./04-proposals.md) | [Next: Chat Assistant →](./06-chat-assistant.md)
