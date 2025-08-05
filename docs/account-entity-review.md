# Account Entity Review and Recommendations

## Current Issues

1. **Missing Metadata**: Account entity lacks created_at, updated_at, created_by fields
2. **Redundant Fields**: Both `name` and `company_name` exist with unclear distinction
3. **Missing Business Fields**: No billing, subscription, or quota tracking
4. **AccountAdmin Issues**: Uses TenantScopedWithMetadata unnecessarily

## Recommended Changes

### 1. Add Metadata to Account
```python
class Account(Base):
    # ... existing fields ...
    
    # Metadata fields
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=True)
```

### 2. Clarify or Remove Redundant Fields
- Option A: Remove `name` and keep only `company_name`
- Option B: Use `name` for display name and `company_name` for legal entity name
- Option C: Remove `company_name` and use only `name`

### 3. Add Business-Critical Fields
```python
# Subscription and billing
subscription_tier = Column(String(50), default="free", nullable=False)
subscription_expires_at = Column(DateTime, nullable=True)
billing_email = Column(String(255), nullable=True)

# Limits and quotas
max_organizations = Column(Integer, default=1, nullable=False)
max_users = Column(Integer, default=10, nullable=False)
max_projects = Column(Integer, default=100, nullable=False)

# Settings and preferences
settings = Column(JSON, default={}, nullable=False)
metadata = Column(JSON, default={}, nullable=False)

# Compliance and audit
is_verified = Column(Boolean, default=False, nullable=False)
verified_at = Column(DateTime, nullable=True)
industry = Column(String(100), nullable=True)
country = Column(String(2), nullable=True)  # ISO country code
```

### 4. Fix AccountAdmin
Since AccountAdmin is account-level, it shouldn't inherit from TenantScopedWithMetadata:

```python
class AccountAdmin(Base):
    """Account admin model - manages account-level administrators"""
    
    __tablename__ = "account_admins"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id = Column(UUID(as_uuid=True), ForeignKey("accounts.id"), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    role = Column(Enum(UserRole), default=UserRole.ACCOUNT_ADMIN, nullable=False)
    
    # Granular permissions
    can_manage_billing = Column(Boolean, default=True, nullable=False)
    can_manage_users = Column(Boolean, default=True, nullable=False)
    can_manage_organizations = Column(Boolean, default=True, nullable=False)
    can_view_analytics = Column(Boolean, default=True, nullable=False)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    created_by = Column(UUID(as_uuid=True), nullable=True)
    
    # Relationships
    account = relationship("Account", back_populates="account_admins")
```

## Questions for Clarification

1. Should we keep both `name` and `company_name` or consolidate to one?
2. What subscription/billing fields are needed?
3. What compliance/regulatory fields might be needed?
4. Should AccountAdmin have granular permissions or just rely on roles?