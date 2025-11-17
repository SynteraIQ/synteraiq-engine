# Rich Filtering Guide

## Overview

The Rich Filtering system enables users to express complex filters using natural language. The AI automatically extracts filters from queries like "show active users in Engineering" and displays them as removable chips in the UI for easy refinement.

## Architecture

### Backend Components

#### 1. Filter Schema Registry (`ai_platform/agents/filters/filter_schemas.py`)

Defines available filters for each entity type with validation rules.

**Example Schema:**
```python
USER_FILTERS = {
    "status": FilterSchema(
        key="status",
        type=FilterType.ENUM,
        description="User account status",
        values=["active", "inactive", "pending", "suspended"],
        aliases=["user status", "account status"],
    ),
    "department": FilterSchema(
        key="department_name",
        type=FilterType.STRING,
        description="Department name",
        extract_from="department_name",
        aliases=["dept", "department", "in department"],
    ),
}
```

**Supported Entity Types:**
- `users` - User management filters
- `roles` - Role/permission filters
- `departments` - Department filters
- `audit` - Audit log filters
- `proposals` - CapEx proposal filters
- `approvals` - Approval workflow filters
- `budgets` - Budget allocation filters
- `projects` - Project/AOP filters

#### 2. Filter Extractor (`ai_platform/agents/filters/filter_extractor.py`)

Parses natural language queries into structured filters using pattern matching (with optional LLM enhancement for complex queries).

**Usage:**
```python
from ai_platform.agents.filters import extract_filters

filters = await extract_filters(
    message="show active users in Engineering",
    entity_type="users",
)
# Returns: {"status": "active", "department_name": "Engineering"}
```

**Extraction Rules:**
- Status keywords: "active", "inactive", "pending", "approved", "rejected"
- Department patterns: "in Engineering", "from IT department", "Engineering dept"
- Priority keywords: "high priority", "low priority"
- "My" filters: "my proposals", "created by me", "my approvals"
- Date patterns: "today", "this week", "last month"

#### 3. Tool Integration

All tools automatically return `applied_filters` in their output:

```python
class ListUsersOutput(ToolOutput):
    users: List[Dict[str, Any]]
    total_count: int
    applied_filters: Optional[Dict[str, Any]] = None  # NEW
    dynamic_components: List[Dict[str, Any]]
```

Tools capture effective filters after execution:

```python
async def run(self, payload: ListUsersInput, context: ToolContext) -> ListUsersOutput:
    # Execute query with filters
    result = await self._service.list_users_with_result(
        status=payload.status,
        department_name=payload.department_name,
        ...
    )
    
    # Capture applied filters for UI
    applied_filters = {
        k: v for k, v in {
            "status": payload.status,
            "department_name": payload.department_name,
        }.items() if v is not None
    }
    
    return ListUsersOutput(
        users=result.data["users"],
        applied_filters=applied_filters if applied_filters else None,
        ...
    )
```

### Frontend Components

#### 1. FilterChips Component (`packages/design-system/components/ai/ai-chat/FilterChips.tsx`)

Displays active filters as removable chips using the existing ChatChip design.

**Props:**
```typescript
interface FilterChipsProps {
  filters: Record<string, any>;
  onRemove: (filterKey: string) => void;
  onClear: () => void;
}
```

**Features:**
- Horizontal scrollable layout
- Individual filter removal (× icon)
- "Clear all" button (when 2+ filters)
- Auto-formatted labels and values

**Example:**
```
Filtered by:  [Status: Active ×]  [Department: Engineering ×]  [Clear all]
```

#### 2. Chat Integration

Filters are displayed above dynamic components in bot messages:

```tsx
// In IQPanelChatMessages.tsx
{message.sender === 'bot' && message.appliedFilters && (
  <FilterChips
    filters={message.appliedFilters}
    onRemove={(key) => handleFilterRemove(message.id, key)}
    onClear={() => handleFilterClearAll(message.id)}
  />
)}
```

**Filter Removal:**
When a user clicks the × on a filter chip, the UI sends a refinement message:
- Remove "Status: Active" → sends "Remove status filter"
- "Clear all" → sends "Show all without filters"

### Data Flow

```
User Message: "show active users in Engineering"
        ↓
FilterExtractor.extract()
        ↓
{status: "active", department_name: "Engineering"}
        ↓
ListUsersTool.run(payload)
        ↓
UserService.list_users_with_result(status="active", department_name="Engineering")
        ↓
ListUsersOutput(users=[...], applied_filters={...})
        ↓
AgentHandleResult(message="...", applied_filters={...})
        ↓
ChatResponse(message="...", applied_filters={...})
        ↓
ChatMapper.to_message_response_dict()
        ↓
{response: {text: "...", applied_filters: {...}}}
        ↓
ChatProvider → Message.appliedFilters
        ↓
FilterChips component renders chips
```

## Natural Language Patterns

### Users
- "show active users" → `{status: "active"}`
- "list users in Engineering" → `{department_name: "Engineering"}`
- "find users with Manager role" → `{role_name: "Manager"}`
- "search for john" → `{search_term: "john"}`

### Proposals
- "show pending proposals" → `{status: "pending_approval"}`
- "high priority proposals" → `{priority: "high"}`
- "my proposals" → `{created_by_me: true}`
- "proposals in IT department" → `{department_name: "IT"}`

### Approvals
- "my pending approvals" → `{status: "pending", my_approvals: true}`
- "approved requests" → `{status: "approved"}`
- "approvals for ProjectX" → `{search_term: "ProjectX"}`

### Budgets
- "show Engineering budget" → `{department_filter: "Engineering"}`
- "FY 2025 budgets" → `{fiscal_year_filter: 2025}`
- "budget summary for this year" → `{fiscal_year_filter: 2025}`

### Projects
- "active projects" → `{status_filter: "active"}`
- "projects in Engineering" → `{department_filter: "Engineering"}`
- "FY 2025 projects" → `{fiscal_year: 2025}`

## Adding New Filters

### 1. Define Schema

Add to `ai_platform/agents/filters/filter_schemas.py`:

```python
MY_ENTITY_FILTERS = {
    "new_filter": FilterSchema(
        key="actual_param_name",  # Service parameter name
        type=FilterType.ENUM,     # or STRING, NUMBER, DATE, BOOLEAN
        description="Human description",
        values=["option1", "option2"],  # For ENUM only
        aliases=["alternative name", "alias"],
    ),
}

ENTITY_FILTER_SCHEMAS["my_entity"] = MY_ENTITY_FILTERS
```

### 2. Update Tool

Ensure your tool's `run()` method captures and returns the filter:

```python
applied_filters = {
    k: v for k, v in {
        "new_filter": payload.new_filter,
        "other_filter": payload.other_filter,
    }.items() if v is not None
}

return MyToolOutput(
    items=result.data["items"],
    applied_filters=applied_filters if applied_filters else None,
    ...
)
```

### 3. Update UI Labels

Add human-friendly labels in `FilterChips.tsx`:

```typescript
const labelMap: Record<string, string> = {
  new_filter: 'My Filter',
  other_filter: 'Other',
  // ...existing labels
};
```

### 4. Test

```
User: "show items with new_filter option1"
  ↓
FilterExtractor extracts: {new_filter: "option1"}
  ↓
Tool executes and returns applied_filters
  ↓
UI renders: [My Filter: Option1 ×]
```

## Conversational Refinement

Users can refine filters conversationally:

```
User: "show active users in Engineering"
Bot: (displays 12 users with filters: Active, Engineering)

User: "now show only managers"
Bot: (adds role filter, displays 3 users with filters: Active, Engineering, Manager)

User: (clicks × on "Active" filter)
Bot: (removes status filter, displays 5 users with filters: Engineering, Manager)

User: "clear all filters"
Bot: (displays all users with no filters)
```

## Best Practices

### Backend

1. **Always return `applied_filters`** - Even if None, include it in the output model
2. **Use exact values** - Return the actual filter values used, not transformed ones
3. **Exclude None/empty** - Only include filters that actually affected the query
4. **Keep it simple** - Filter keys should match service parameters when possible

### Frontend

1. **Format for humans** - Convert snake_case to Title Case, show friendly values
2. **Validate before removing** - Ensure filter exists before sending removal message
3. **Preserve context** - When refining, keep unaffected filters from previous query
4. **Show feedback** - Use loading states during filter refinement

### Filter Design

1. **Use enums for fixed sets** - Status, priority, category should be enums
2. **Use strings for freeform** - Names, search terms, descriptions
3. **Provide aliases** - Include common alternative phrasings
4. **Be consistent** - Use similar patterns across entity types

## Troubleshooting

### Filters not appearing in UI

Check:
1. Tool returns `applied_filters` in output
2. `AgentHandleResult` includes `applied_filters`
3. `ChatResponse` carries `applied_filters` through
4. `ChatMapper` extracts and passes `applied_filters`
5. Frontend `Message` type includes `appliedFilters?`

### Filter extraction not working

Check:
1. Entity type exists in `ENTITY_FILTER_SCHEMAS`
2. Filter schema has correct aliases
3. Pattern matches in `FilterExtractor._extract_with_rules()`
4. Service accepts the filter parameter

### Filter removal doesn't work

Check:
1. `handleFilterRemove` sends proper refinement message
2. `FilterExtractor` recognizes "remove X filter" pattern
3. Tool re-executes without the removed filter
4. New response has updated `applied_filters`

## Future Enhancements

### LLM-Powered Extraction (Planned)

For complex queries, use LLM to extract filters:

```python
# In FilterExtractor._extract_with_llm()
prompt = f"""
Extract filters from: "{message}"

Available filters:
{get_filter_descriptions(entity_type)}

Return JSON: {{"filter_key": "value", ...}}
"""

response = await llm_client.complete(prompt)
return json.loads(response)
```

### Context Persistence (Planned)

Store active filters in Redis conversation context:

```python
# In LLMContextService
await redis.hset(
    f"conversation:{conversation_id}",
    "active_filters",
    json.dumps({"entity_type": "users", "filters": {...}})
)
```

### Advanced Operators (Future)

Support complex filters:
- Range: "users created between Jan and Mar"
- Negation: "proposals not in Engineering"
- OR logic: "status is pending or approved"
- Comparison: "budgets over 100k"

## Examples

### Complete User Flow

```python
# 1. User types: "show active users in Engineering"

# 2. FilterExtractor.extract()
filters = {
    "status": "active",
    "department_name": "Engineering"
}

# 3. ListUsersTool.run()
result = await user_service.list_users_with_result(
    status="active",
    department_name="Engineering",
    ...
)

# 4. Tool returns
ListUsersOutput(
    users=[...12 users...],
    total_count=12,
    applied_filters={
        "status": "active",
        "department_name": "Engineering"
    }
)

# 5. UI renders
"""
Here are the active users in the Engineering department:

Filtered by:  [Status: Active ×]  [Department: Engineering ×]

[UsersTable with 12 rows]
"""

# 6. User clicks × on "Status: Active"
# UI sends: "Remove status filter"

# 7. FilterExtractor recognizes removal
filters = {
    "department_name": "Engineering"  # status removed
}

# 8. Tool re-executes and returns 18 users
# UI updates with new filter chips (only Department)
```

## Summary

Rich Filtering provides:
- ✅ Natural language filter extraction
- ✅ Visual filter feedback (chips)
- ✅ Easy refinement (click to remove)
- ✅ Conversational adjustments
- ✅ Consistent across all entity types
- ✅ Extensible for new filters

The system bridges natural language and structured queries, making data exploration intuitive while maintaining precision and transparency.

