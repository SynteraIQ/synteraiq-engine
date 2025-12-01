# Chapter 8: Frequently Asked Questions (FAQ)

This chapter answers common questions about the CapEx system.

---

## General Questions

### How do I reset my password?

**For Azure SSO users:**
Password is managed by your organization's IT department through Microsoft Azure. Contact your IT helpdesk.

**For email/password users:**
1. On the login page, click **"Forgot Password"**
2. Enter your email address
3. Check your email for a reset link
4. Click the link and create a new password

---

### How do I change my notification settings?

1. Click your profile icon in the top-right corner
2. Select **"Settings"** or **"Profile"**
3. Navigate to the **"Notifications"** tab
4. Toggle notification types on/off
5. Select your preferred delivery channels (email, in-app)
6. Click **"Save Preferences"**

---

### Who do I contact for technical issues?

Contact your organization's system administrator or IT helpdesk. They can:
- Reset your access
- Update your role assignments
- Troubleshoot login issues
- Escalate technical problems

---

### Can I access the system on my mobile device?

Yes, the system is accessible via mobile web browsers. The interface adapts for smaller screens. Native mobile apps may be available depending on your organization's deployment.

---

## Proposal Questions

### What's the difference between budgeted and unbudgeted proposals?

| Budgeted | Unbudgeted |
|----------|------------|
| Linked to an AOP project | No AOP link required |
| Uses pre-allocated budget | Requests new/additional funding |
| Faster approval (budget exists) | May need extra justification |
| Must not exceed available budget | No budget constraint |

**When to use Budgeted:** When the expense was planned in the Annual Operating Plan.

**When to use Unbudgeted:** For unexpected needs or projects not in the original plan.

---

### Why can't I edit my proposal?

Proposals can only be edited when in **Draft** status. Once submitted:
- The proposal is **locked** for editing
- Budget is **reserved**
- Workflow is **active**

**To make changes:**
1. If still pending: Request the approver to reject it
2. Once rejected: Click **"Revise"** to return to Draft
3. Make your changes
4. Submit again

---

### What happens if my proposal is rejected?

When a proposal is rejected:
1. You receive a notification with the rejection reason
2. Reserved budget is released
3. The proposal moves to **Rejected** status
4. You can click **"Revise"** to return it to Draft
5. Address the feedback from the approver
6. Submit again for a new review

> **Tip:** Read the rejection comments carefully and address all concerns before resubmitting.

---

### How long does approval take?

Approval time depends on:
- **Amount** - Higher amounts require more approval levels
- **Approval matrix** - Your organization's configured SLAs
- **Approver availability** - Individual response times

**Typical SLAs:**
- Standard: 72 hours per level
- High priority: 48 hours per level
- Critical: 24 hours per level

**Example timeline for ₹75L proposal:**
- Level 1 (HOD): Up to 72 hours
- Level 2 (GM): Up to 72 hours
- Level 3 (VP): Up to 72 hours
- Total: Up to 9 business days

---

### Can I withdraw a submitted proposal?

Yes, you can withdraw a proposal that hasn't been fully approved:

1. Open the proposal
2. Click **"Withdraw"**
3. Confirm the action

**Effects of withdrawal:**
- Reserved budget is released
- Proposal status changes to Withdrawn
- Workflow is terminated
- You cannot resubmit (create a new proposal instead)

---

### What supporting documents should I attach?

Recommended attachments vary by amount and type:

| Proposal Amount | Recommended Documents |
|-----------------|----------------------|
| < ₹10L | Brief justification is usually sufficient |
| ₹10L - ₹50L | Vendor quotes, basic specifications |
| ₹50L - ₹100L | Multiple quotes, detailed specs, ROI analysis |
| > ₹100L | Full business case, competitive analysis, implementation plan |

---

## Approval Questions

### How do I delegate an approval?

If you need someone else to approve on your behalf:

1. Open the approval request
2. Click **"Delegate"**
3. Search for and select the delegate
4. Add a note explaining the delegation
5. Confirm

> **Note:** Delegation must be enabled for your approval level. Contact your administrator if you can't delegate.

---

### What if I miss the SLA deadline?

If you don't act within the SLA timeframe:
- The item is marked as **overdue**
- You may receive reminder notifications
- Depending on configuration, it may auto-escalate
- The proposal submitter may see delays

**Best practice:** Check your pending approvals daily and act promptly.

---

### Can I change my approval decision?

Once you've approved or rejected a proposal:
- **Approved and moved to next level:** Cannot be changed
- **Approved and fully complete:** Cannot be changed
- **Rejected:** The submitter can revise and resubmit

If you made an error, contact your administrator to discuss options.

---

### What does "Request Changes" do?

**Request Changes** is an alternative to rejection:
- Returns the proposal to the submitter
- Allows them to make modifications without full rejection
- Preserves the workflow position
- Less severe than rejection

Use this when you would approve with minor modifications.

---

## Budget Questions

### Why does it show insufficient budget?

"Insufficient budget" appears when:
- Your proposal amount exceeds the available budget for the selected AOP project
- Available = Planned - Allocated - Reserved

**Solutions:**
1. Reduce the proposal amount
2. Select a different AOP project with more budget
3. Use cross-utilization to get budget from other sources
4. Create an unbudgeted proposal (requires stronger justification)

---

### What is cross-utilization?

Cross-utilization allows you to use budget from other sources when your primary AOP project doesn't have enough funds.

**Types:**
| Type | Source | Approval Required |
|------|--------|-------------------|
| Internal | Other projects in your department | HOD approval |
| External | Projects in other departments | HOD + SPG approval |

**Process:**
1. Submit proposal with shortfall
2. System creates cross-utilization request
3. Donor department(s) approve the transfer
4. Budget is transferred
5. Main proposal continues to approval

---

### How is available budget calculated?

```
Available Budget = Planned Budget - Allocated - Reserved
```

| Term | Meaning |
|------|---------|
| **Planned** | Original AOP allocation for the fiscal year |
| **Allocated** | Budget committed to approved proposals |
| **Reserved** | Budget held by pending proposals |
| **Available** | What's left for new proposals |

> **Note:** Actual spending (actuals) is tracked separately and doesn't affect Available Budget.

---

### Why is my budget showing as reserved?

Budget is reserved when:
- You submitted a proposal that's pending approval
- Someone else submitted a proposal against the same AOP project

Reserved budget returns to available if the proposal is:
- Rejected
- Withdrawn
- Cancelled

---

## Chat Assistant Questions

### What can I ask the chat assistant?

The chat assistant can help with:
- Viewing your proposals and approvals
- Explaining processes and workflows
- Answering questions about features
- Checking budget status
- Navigating to specific pages

**Example questions:**
- "Show my pending proposals"
- "What approvals do I have?"
- "How do I create a proposal?"
- "What's the available budget for my department?"

---

### Why doesn't the assistant understand my question?

Try these approaches:
1. **Be more specific** - "Show my proposals" instead of "Show stuff"
2. **Use system terminology** - "proposals", "approvals", "AOP"
3. **Ask simpler questions** - Break complex requests into parts
4. **Rephrase** - Try different wording

---

### Can the assistant approve proposals for me?

No. The assistant can show you pending approvals and provide information, but you must take approval actions yourself through the UI. This ensures proper accountability and audit trails.

---

## Technical Questions

### Why am I seeing an error when uploading AOP data?

Common upload errors and solutions:

| Error | Cause | Solution |
|-------|-------|----------|
| "Invalid department" | Department name doesn't match | Use exact names from the system |
| "Invalid amount" | Non-numeric value | Ensure numbers only, no text |
| "Duplicate project" | Same name exists | Use unique names or update mode |
| "Missing required field" | Empty required column | Fill all required fields |

---

### How do I export my proposal data?

1. Go to the Proposals list
2. Apply any desired filters
3. Click the **"Export"** button
4. Select format (Excel, CSV, PDF)
5. Download the file

---

### Is my data secure?

Yes. The system implements:
- Encrypted connections (HTTPS)
- Role-based access control
- Audit logging of all actions
- Data isolation between organizations
- Regular security updates

Contact your administrator for your organization's specific security policies.

---

## Getting More Help

### In-App Resources

- **Chat Assistant** - Quick answers to common questions
- **Help tooltips** - Hover over (?) icons for explanations
- **This manual** - Comprehensive documentation

### External Resources

- **System Administrator** - For access, roles, and configuration
- **IT Helpdesk** - For technical issues and login problems
- **Finance Team** - For budget and process questions

---

[← Back to Admin Guide](./07-admin-guide.md) | [Back to Contents](./README.md)
