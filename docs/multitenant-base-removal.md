# MultiTenantBase Removal

## Summary
Removed `MultiTenantBase` class as it was redundant with `TenantScopedWithMetadata`.

## Changes Made

### 1. Updated `AccountAdmin` Model
- Changed from inheriting `MultiTenantBase` to `TenantScopedWithMetadata`
- `AccountAdmin` now has `organization_id` field (nullable) for consistency
- This is appropriate as `AccountAdmin` is account-level, so `organization_id` will typically be null

### 2. Removed `MultiTenantBase` Class
- Deleted the entire `MultiTenantBase` class from `base.py`
- All its functionality is already provided by `TenantScopedWithMetadata`

## Benefits
1. **Single Base Class**: Eliminates confusion by having only one tenant-scoped base class
2. **Consistency**: All tenant-scoped models now use the same base class
3. **Flexibility**: Models that don't need `organization_id` can leave it null
4. **Simplicity**: Reduces code duplication and maintenance overhead

## Model Hierarchy After Change
```
Base (from SQLAlchemy)
├── BaseTenantScoped (mixin with account_id, organization_id)
└── TenantScopedWithMetadata (Base + BaseTenantScoped + metadata fields)
    ├── Account
    ├── AccountAdmin (organization_id will be null)
    ├── Organization
    ├── User
    ├── CapExProposal
    ├── Workflow
    └── ... (all other tenant-scoped models)
```

## Migration Notes
- No database migration needed as `AccountAdmin` table will simply have a nullable `organization_id` column
- Existing code continues to work as `TenantScopedWithMetadata` provides all fields that `MultiTenantBase` had