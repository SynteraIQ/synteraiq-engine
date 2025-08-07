# SQLAlchemy Relationship Design Principles

## 🎯 Executive Summary

**USE `back_populates` - NOT `backref`**

This is our standard across the entire codebase for consistency, clarity, and maintainability.

---

## 📋 Quick Reference

### ✅ CORRECT - Use `back_populates`
```python
# Parent Entity
class Account(BaseEntity):
    workspaces = relationship("Workspace", back_populates="account", cascade="all, delete-orphan")

# Child Entity  
class Workspace(BaseEntity):
    account_id = Column(UUID, ForeignKey("accounts.id"))
    account = relationship("Account", back_populates="workspaces")
```

### ❌ WRONG - Don't use `backref`
```python
# Parent Entity
class Account(BaseEntity):
    workspaces = relationship("Workspace", backref="account")  # DON'T DO THIS

# Child Entity
class Workspace(BaseEntity):
    account_id = Column(UUID, ForeignKey("accounts.id"))
    # No relationship() defined here - hidden by backref
```

---

## 🔍 Common Issues and Solutions

### Issue 1: Circular Import Errors

**Problem**: When using `back_populates`, you might get circular import errors.

**Solution**: Use string references and ensure proper import structure:
```python
# Use string references, not direct imports
workspaces = relationship("Workspace", back_populates="account")  # "Workspace" as string

# In __init__.py, import in correct order
from .account import Account
from .workspace import Workspace  # After Account
```

### Issue 2: Lazy Loading Issues with Serialization

**Problem**: When converting to JSON/Pydantic, relationships may not be loaded.

**Solution**: Use explicit loading strategies:
```python
# Option 1: Eager loading in query
stmt = select(Account).options(selectinload(Account.workspaces))

# Option 2: Set lazy loading strategy in relationship
workspaces = relationship("Workspace", back_populates="account", lazy="joined")

# Option 3: Explicit loading in service layer
async def get_account_with_workspaces(account_id: UUID):
    account = await session.get(Account, account_id)
    await session.refresh(account, ["workspaces"])  # Explicit load
    return account
```

### Issue 3: Self-Referential Relationships

**Problem**: Parent-child relationships on the same table.

**Solution**: Use `remote_side` with `back_populates`:
```python
class Workspace(BaseEntity):
    parent_id = Column(UUID, ForeignKey("workspaces.id"))
    
    # Parent relationship
    parent = relationship(
        "Workspace", 
        back_populates="children",
        remote_side="Workspace.id"  # Points to the parent's ID
    )
    
    # Children relationship
    children = relationship(
        "Workspace",
        back_populates="parent",
        cascade="all, delete-orphan"
    )
```

### Issue 4: One-to-One Relationships

**Problem**: Ensuring only one related object.

**Solution**: Use `uselist=False`:
```python
class Account(BaseEntity):
    security_config = relationship(
        "AccountSecurityConfig",
        back_populates="account",
        uselist=False,  # Makes it one-to-one
        cascade="all, delete-orphan"
    )

class AccountSecurityConfig(BaseEntity):
    account_id = Column(UUID, ForeignKey("accounts.id"), unique=True)  # unique=True
    account = relationship("Account", back_populates="security_config")
```

---

## 🏗️ Design Patterns

### 1. Standard One-to-Many Pattern
```python
# Parent (One)
class Account(BaseEntity):
    workspaces = relationship(
        "Workspace",
        back_populates="account",
        cascade="all, delete-orphan",
        order_by="Workspace.name"  # Optional ordering
    )

# Child (Many)
class Workspace(BaseEntity):
    account_id = Column(UUID, ForeignKey("accounts.id"), nullable=False)
    account = relationship("Account", back_populates="workspaces")
```

### 2. Many-to-Many Pattern
```python
# Association Table
user_roles = Table('user_roles', Base.metadata,
    Column('user_id', UUID, ForeignKey('users.id')),
    Column('role_id', UUID, ForeignKey('roles.id'))
)

# First Entity
class User(BaseEntity):
    roles = relationship(
        "Role",
        secondary=user_roles,
        back_populates="users"
    )

# Second Entity
class Role(BaseEntity):
    users = relationship(
        "User",
        secondary=user_roles,
        back_populates="roles"
    )
```

### 3. Association Object Pattern (Many-to-Many with Extra Data)
```python
class UserRole(BaseEntity):
    __tablename__ = "user_roles"
    
    user_id = Column(UUID, ForeignKey("users.id"))
    role_id = Column(UUID, ForeignKey("roles.id"))
    assigned_at = Column(DateTime)  # Extra data
    assigned_by = Column(UUID)      # Extra data
    
    user = relationship("User", back_populates="user_roles")
    role = relationship("Role", back_populates="user_roles")

class User(BaseEntity):
    user_roles = relationship("UserRole", back_populates="user")

class Role(BaseEntity):
    user_roles = relationship("UserRole", back_populates="role")
```

---

## 🚨 Why Frontend Might Have Issues

### Common Frontend Integration Problems:

1. **Serialization Depth**: Relationships can cause infinite recursion
   ```python
   # PROBLEM: Account -> Workspace -> Account -> Workspace...
   
   # SOLUTION: Use Pydantic models with explicit fields
   class WorkspaceResponse(BaseModel):
       id: UUID
       name: str
       # Don't include full account object
       account_id: UUID  # Just the ID
   ```

2. **N+1 Query Problem**: Each relationship triggers a new query
   ```python
   # PROBLEM: Fetches accounts, then queries for each workspace
   accounts = await session.execute(select(Account))
   
   # SOLUTION: Eager load relationships
   accounts = await session.execute(
       select(Account).options(selectinload(Account.workspaces))
   )
   ```

3. **Async Session Closure**: Relationships accessed after session close
   ```python
   # PROBLEM
   async def get_account(account_id: UUID):
       async with get_session() as session:
           account = await session.get(Account, account_id)
       # Session closed here
       return account  # Accessing account.workspaces will fail
   
   # SOLUTION: Load relationships within session
   async def get_account(account_id: UUID):
       async with get_session() as session:
           stmt = select(Account).options(
               selectinload(Account.workspaces)
           ).where(Account.id == account_id)
           result = await session.execute(stmt)
           return result.scalar_one()
   ```

---

## 📏 Rules and Standards

### MUST Follow:

1. **Always use `back_populates`** for bidirectional relationships
2. **Always use string names** for related classes (avoid circular imports)
3. **Always define both sides** of the relationship explicitly
4. **Always use `cascade="all, delete-orphan"`** for owned relationships
5. **Always use `nullable=False`** for required foreign keys

### MUST Avoid:

1. **Never use `backref`** - it hides relationships
2. **Never mix `backref` and `back_populates`** in the same codebase
3. **Never forget `uselist=False`** for one-to-one relationships
4. **Never serialize raw SQLAlchemy objects** to JSON (use Pydantic)
5. **Never access relationships** outside of an active session

---

## 🔧 Migration Guide

### Converting from `backref` to `back_populates`:

**Before (with backref):**
```python
class Parent(BaseEntity):
    children = relationship("Child", backref="parent")

class Child(BaseEntity):
    parent_id = Column(UUID, ForeignKey("parents.id"))
```

**After (with back_populates):**
```python
class Parent(BaseEntity):
    children = relationship("Child", back_populates="parent")

class Child(BaseEntity):
    parent_id = Column(UUID, ForeignKey("parents.id"))
    parent = relationship("Parent", back_populates="children")
```

---

## 🧪 Testing Relationships

```python
# Test that relationships work both ways
async def test_bidirectional_relationship():
    # Create parent
    account = Account(name="Test Corp")
    
    # Create child
    workspace = Workspace(name="HQ")
    
    # Associate via parent
    account.workspaces.append(workspace)
    
    # Verify bidirectional
    assert workspace.account == account
    assert workspace in account.workspaces
    
    # Save and verify persistence
    session.add(account)
    await session.commit()
    
    # Verify in new session
    async with get_session() as new_session:
        loaded_workspace = await new_session.get(Workspace, workspace.id)
        assert loaded_workspace.account_id == account.id
```

---

## 📚 Additional Resources

- [SQLAlchemy Relationship Patterns](https://docs.sqlalchemy.org/en/20/orm/basic_relationships.html)
- [Async SQLAlchemy Best Practices](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- [Preventing N+1 Queries](https://docs.sqlalchemy.org/en/20/orm/loading_relationships.html)