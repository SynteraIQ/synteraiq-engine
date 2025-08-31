# SynteraIQ Engine - Quick Reference

## 🚨 CRITICAL RULES

### 1. Architecture (STRICT)
```
Router → Service → Repository → Entity
```
- **Router**: HTTP only, NO business logic, handle ServiceResult
- **Service**: ALL business logic, return ServiceResult
- **Repository**: DB operations only
- **NEVER**: Router → Repository (skip service)

### 2. ServiceResult Handling
```python
# In Router - ALWAYS do this:
result = await service.method(...)
if not result.success:
    raise HTTPException(500, detail=result.message)
data = result.data  # Extract actual data
```

### 3. Common Fixes
```python
# TypeError: ServiceResult not iterable
for item in result:        # ❌ WRONG
for item in result.data:   # ✅ RIGHT

# Transaction Error
@transactional()  # Needs (self, session: AsyncSession, ...)
# If service has self.session, remove @transactional()
```

### 4. Test Account
- Email: `test@example.com`
- Password: `Test@123`
- Never change these!

### 5. Commands
```bash
python3 validate_imports.py  # Run FIRST to catch import errors!
task dev              # Start server
pkill -f uvicorn      # ALWAYS kill after testing
task db:init          # Run migrations
pip install -r requirements.txt  # Fix import errors
```

### 6. Import Rules (CRITICAL)
```python
# ❌ NEVER import inside functions (runtime errors!)
async def method():
    from some_module import Something  # FAILS AT RUNTIME

# ✅ ALWAYS import at top of file (startup errors!)
from some_module import Something  # FAILS AT STARTUP - GOOD!
async def method():
    use Something
```

## ❌ DON'T DO
1. Business logic in routers
2. Direct DB access in routers  
3. Skip ServiceResult handling
4. Leave servers running

## ✅ DO
1. All logic in services
2. Handle ServiceResult.data
3. Kill servers after testing
4. Follow Router→Service→Repo

---
**ONE RULE**: Business logic ONLY in services!