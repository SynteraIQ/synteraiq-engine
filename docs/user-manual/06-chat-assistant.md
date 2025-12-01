# Chapter 6: AI Chat Assistant

This chapter covers the AI-powered chat assistant that helps you navigate the CapEx system and perform actions quickly.

---

## 6.1 Introduction to the Chat Assistant

### What is the Chat Assistant?

The Chat Assistant is an AI-powered helper that can:
- Answer questions about the CapEx system
- Show your proposals and approvals
- Explain processes and workflows
- Help you navigate to features
- Provide quick access to common tasks

[Screenshot: Chat button/panel]

### Opening the Chat

Access the chat assistant by:
1. Clicking the **Chat** icon in the main navigation
2. Using the keyboard shortcut (if available)
3. Clicking the chat bubble in the bottom-right corner

### Chat Interface

The chat panel includes:
- **Message input** - Type your questions here
- **Conversation history** - Previous messages in the session
- **Response area** - Assistant's replies with data and actions
- **Suggestions** - Quick follow-up options

[Screenshot: Chat interface layout]

---

## 6.2 What Can You Ask?

### Categories of Questions

| Category | Examples |
|----------|----------|
| **Your Data** | "Show my pending proposals", "What approvals do I have?" |
| **How-To** | "How do I create a proposal?", "How do I approve a request?" |
| **Information** | "What's the approval process?", "What are the spending thresholds?" |
| **Navigation** | "Take me to the AOP page", "Where do I upload budget data?" |
| **Status** | "What's the status of CPX-2025-12-00001?" |

---

## 6.3 Common Questions & Commands

### Viewing Your Proposals

**Show all my proposals:**
```
You: Show my proposals
Assistant: Here are your recent proposals:
[Table showing your proposals with status, amount, and dates]
```

**Filter by status:**
```
You: Show my pending proposals
You: List my approved proposals from this year
You: What proposals have been rejected?
```

[Screenshot: Chat conversation showing proposals list]

### Checking Approvals

**For approvers:**
```
You: What approvals are waiting for me?
Assistant: You have 3 pending approvals:
[Table showing proposals awaiting your approval]
```

**Check specific proposal:**
```
You: Show details for CPX-2025-12-00001
Assistant: Here are the details for that proposal:
[Proposal summary with key information]
```

### Understanding Processes

**Approval workflow:**
```
You: How does the approval process work?
Assistant: The approval process follows these steps:
1. Submit your proposal
2. First-level approver (typically HOD) reviews
3. Based on amount, additional levels may be required
4. You'll be notified of the final decision
```

**Creating proposals:**
```
You: How do I create a new proposal?
Assistant: To create a new proposal:
1. Click "New Proposal" on the dashboard
2. Fill in the basic information...
[Step-by-step guidance]
```

### Budget Questions

```
You: What's the available budget for my department?
Assistant: Your department (Engineering) has:
- Total Budget: ₹150L
- Allocated: ₹80L
- Available: ₹70L
```

```
You: What is cross-utilization?
Assistant: Cross-utilization allows you to use budget from other
projects when your primary project has insufficient funds...
```

---

## 6.4 Working with Chat Responses

### Data Tables in Responses

The assistant can display data in formatted tables:

[Screenshot: Chat with data table]

Tables may include:
- Proposal lists with status
- Approval queues
- Budget summaries
- Project lists

### Action Buttons

Some responses include action buttons for quick actions:

| Button | Action |
|--------|--------|
| **View Details** | Opens the full detail page |
| **Approve** | Quick approval (for approvers) |
| **Create New** | Opens the creation form |
| **Download** | Exports data if available |

[Screenshot: Chat response with action buttons]

### Follow-Up Suggestions

After each response, the assistant may suggest follow-up questions:

```
Suggestions:
• "Show me the details"
• "How do I approve this?"
• "What's the approval history?"
```

Click any suggestion to ask that question.

---

## 6.5 Tips for Better Results

### Be Specific

More specific questions get better answers:

| Less Effective | More Effective |
|----------------|----------------|
| "Show stuff" | "Show my pending proposals" |
| "Help" | "How do I create a budgeted proposal?" |
| "Budget" | "What's the available budget for IT department?" |

### Use Filters

Include filters in your questions:
- "Show proposals from last month"
- "List high-priority approvals"
- "What budgeted proposals are pending?"

### Ask Follow-Up Questions

Continue the conversation for more details:
```
You: Show my pending proposals
Assistant: [Shows 3 proposals]

You: Tell me more about the first one
Assistant: [Shows detailed information]

You: What's the approval status?
Assistant: [Shows approval chain progress]
```

### Context Awareness

The assistant remembers context within a session:
- It knows which proposal you were just discussing
- It can refer back to previous answers
- It understands "this", "that", "the first one"

---

## 6.6 What the Assistant Cannot Do

### Current Limitations

The assistant currently cannot:
- Create proposals on your behalf (you need to use the form)
- Approve proposals for you (you must take the action)
- Access files or attachments
- Modify system configurations
- Access data outside your permissions

### When to Use the UI

Use the regular interface when you need to:
- Create or edit proposals
- Upload documents
- Configure settings
- Perform bulk operations
- Access detailed reports

---

## 6.7 Chat Sessions and History

### Session Continuity

- Conversations persist within a session
- Closing and reopening continues the same conversation
- Context is maintained for follow-up questions

### Starting a New Conversation

To start fresh:
1. Click the **"New Chat"** button
2. Or close the panel and wait for session timeout

### Conversation History

View past conversations:
1. Click the **History** icon in the chat panel
2. Select a previous conversation
3. Continue or reference past discussions

---

## 6.8 Privacy and Security

### What Data is Shared

The assistant only accesses:
- Data you have permission to view
- Your own proposals and assigned approvals
- General system information

### What is Not Shared

The assistant cannot access:
- Other users' private data
- Data outside your workspace/department scope
- Confidential configuration settings

### Audit Logging

All chat interactions are logged for:
- Compliance and audit purposes
- Improving assistant accuracy
- Security monitoring

---

## 6.9 Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| Assistant doesn't understand | Rephrase with more specific terms |
| "I can't help with that" | Request may be outside capabilities |
| Outdated information | Try refreshing or starting new chat |
| No response | Check internet connection, try again |

### Getting Better Answers

If the assistant's response isn't helpful:
1. Try rephrasing your question
2. Be more specific about what you need
3. Provide context (e.g., proposal number)
4. Ask simpler, focused questions

### Feedback

If you encounter issues or have suggestions:
- Use the feedback option in the chat (if available)
- Report to your system administrator
- Note the conversation context for troubleshooting

---

## Summary

You should now be able to:
- Open and use the chat assistant
- Ask common questions about proposals and approvals
- Understand and interact with chat responses
- Use tips for getting better answers
- Know what the assistant can and cannot do
- Access conversation history

---

[Back to Approvals](./05-approvals.md) | [Next: Admin Guide](./07-admin-guide.md)
