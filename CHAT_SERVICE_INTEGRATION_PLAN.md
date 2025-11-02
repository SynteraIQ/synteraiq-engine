# ChatService Integration Plan

## 🎯 Goal
Integrate ChatSessionService into ChatService to complete the TODOs and provide full persistence.

## 🔍 Understanding Current Architecture

### Two Types of Storage:
1. **Redis** (_get_chat_history, _save_chat_interaction)
   - Purpose: Short-term LLM context
   - Use: AI conversation memory within a session
   - Status: ✅ Implemented and needed

2. **Database** (should use ChatSessionService)
   - Purpose: Long-term persistent storage
   - Use: User can view/search past conversations
   - Status: ❌ TODO - needs implementation

### Not Duplicates - Complementary!
- Redis = AI's short-term memory (for context window)
- Database = User's long-term history (for review)

---

## 🔧 Required Changes

### 1. Add ChatSessionService to __init__ (Line 65)
```python
def __init__(self, session: AsyncSession, current_user_id: Optional[UUID] = None, request_id: Optional[str] = None):
    super().__init__(session, current_user_id, request_id)
    self.session = session
    self.current_user_id = current_user_id
    self.request_id = request_id
    self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")
    self.langchain_agent = LangChainAgent(session)
    # ADD THIS:
    self.chat_session_service = ChatSessionService(
        session=session,
        current_user_id=current_user_id,
        request_id=request_id
    )
```

### 2. Fix TODO #1: _get_user_context (Line 227)
This needs UserRepository to fetch actual user data.

```python
async def _get_user_context(
    self,
    user_id: UUID,
    workspace_id: UUID
) -> Dict[str, Any]:
    """Get user-specific context (role, permissions, recent activity)"""
    
    # Use UserRepository to get real data
    from core_platform.repositories.core.user import UserRepository
    from core_platform.repositories.rbac.user_role import UserRoleRepository
    
    user_repo = UserRepository(self.session)
    user_role_repo = UserRoleRepository(self.session)
    
    user = await user_repo.get_by_id(user_id)
    if not user:
        return {"user_role": "guest", "permissions": [], "recent_activity": []}
    
    # Get user roles
    user_roles = await user_role_repo.get_user_roles(user_id)
    role_names = [ur.role.name for ur in user_roles if ur.role]
    
    return {
        "user_name": f"{user.first_name} {user.last_name}" if user.first_name else user.email,
        "user_role": role_names[0] if role_names else "member",
        "all_roles": role_names,
        "email": user.email,
        "permissions": []  # Could extend to fetch actual permissions
    }
```

### 3. Fix TODO #2: _log_interaction (Line 443)
Delegate to ChatSessionService to save to database.

```python
async def _log_interaction(
    self,
    session: AsyncSession,
    user_id: UUID,
    workspace_id: UUID,
    message: str,
    response: str,
    session_id: Optional[UUID] = None
) -> None:
    """Log chat interaction for audit and analytics"""
    
    try:
        # Save to database via ChatSessionService
        if session_id:
            await self.chat_session_service.add_message(
                session_id=session_id,
                user_id=user_id,
                role="user",
                content=message
            )
            await self.chat_session_service.add_message(
                session_id=session_id,
                user_id=user_id,
                role="assistant",
                content=response
            )
        
        self.logger.info(
            "Chat interaction logged to database",
            extra={
                "user_id": str(user_id),
                "workspace_id": str(workspace_id),
                "session_id": str(session_id) if session_id else None,
                "message_length": len(message),
                "response_length": len(response)
            }
        )
    except Exception as e:
        self.logger.error(f"Failed to log interaction to database: {e}", exc_info=True)
        # Don't fail the chat if logging fails
```

### 4. Fix TODO #3: get_chat_history_clean (Line 655)
Delegate to ChatSessionService to retrieve from database.

```python
# Inside get_chat_history_clean, replace TODO with:
# Get sessions from database via ChatSessionService
sessions = await self.chat_session_service.list_user_sessions(
    user_id=user_id,
    workspace_id=workspace_id,
    limit=limit,
    offset=offset
)

history = []
for session_obj in sessions:
    # Get messages for each session
    messages = await self.chat_session_service.get_messages_for_session(session_obj.id)
    history.append({
        "session_id": str(session_obj.id),
        "title": session_obj.title,
        "created_at": session_obj.created_at.isoformat(),
        "message_count": len(messages),
        "messages": [
            {
                "role": msg.role.value,
                "content": msg.content,
                "created_at": msg.created_at.isoformat()
            }
            for msg in messages[-5:]  # Last 5 messages per session
        ]
    })

return ServiceResult(
    success=True,
    status=ServiceResultStatus.SUCCESS,
    message="Chat history retrieved successfully",
    data={
        "history": history,
        "total": len(sessions),
        "limit": limit,
        "offset": offset
    }
)
```

### 5. Fix TODO #4: clear_chat_history_clean (Line 719)
Delegate to ChatSessionService to delete from database.

```python
# Inside clear_chat_history_clean, replace TODO with:
# Get all user sessions
sessions = await self.chat_session_service.list_user_sessions(
    user_id=user_id,
    workspace_id=workspace_id,
    limit=1000  # Get all
)

# Delete each session
deleted_count = 0
for session_obj in sessions:
    deleted = await self.chat_session_service.delete_session(session_obj.id, user_id)
    if deleted:
        deleted_count += 1

return ServiceResult(
    success=True,
    status=ServiceResultStatus.SUCCESS,
    message=f"Cleared {deleted_count} chat sessions",
    data={
        "deleted_count": deleted_count
    }
)
```

---

## 📋 Summary of Changes

| TODO | Location | Fix | Lines |
|------|----------|-----|-------|
| #1 | Line 227 | Add UserRepository for real user context | ~20 |
| #2 | Line 443 | Delegate to ChatSessionService.add_message | ~25 |
| #3 | Line 655 | Delegate to ChatSessionService.list_user_sessions | ~30 |
| #4 | Line 719 | Delegate to ChatSessionService.delete_session | ~15 |

**Total changes:** ~90 lines
**Methods kept:** _get_chat_history, _save_chat_interaction (they use Redis, not duplicates!)

---

## ✅ Expected Result

- ✅ ChatService integrated with ChatSessionService
- ✅ All 4 TODOs completed
- ✅ Database persistence working
- ✅ Redis context preserved for AI
- ✅ No duplicate functionality
- ✅ Clean architecture maintained

Ready to implement?
