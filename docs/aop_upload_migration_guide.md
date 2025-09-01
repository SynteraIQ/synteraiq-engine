# AOP Upload Service Migration Guide

## Overview

This guide covers the migration from the current AOP upload service to the improved version with proper transaction boundaries, enhanced error handling, and rollback capabilities.

## Key Improvements

### 1. **Proper Transaction Boundaries**
- **Before**: Single large transaction for entire upload
- **After**: Separate transactions for parsing, batch processing, and audit logging

### 2. **Batch Processing** 
- **Before**: Row-by-row processing in single transaction
- **After**: Configurable batch sizes with independent transactions per batch

### 3. **Enhanced Error Handling**
- **Before**: Partial failures could leave system in inconsistent state
- **After**: Proper error isolation with detailed reporting

### 4. **Rollback Capability**
- **Before**: No rollback mechanism for partial uploads
- **After**: Full rollback capability with audit trail

### 5. **Better Audit Trail**
- **Before**: Basic upload history
- **After**: Comprehensive session tracking with detailed audit events

## Architecture Changes

### New Components

1. **BatchProcessor**: Handles batch processing with transaction boundaries
2. **AuditTrailManager**: Enhanced audit logging
3. **RollbackManager**: Rollback operations with safety checks
4. **UploadSession**: Session tracking for complete upload lifecycle

### Processing Flow

```
OLD FLOW:
Parse → Validate → Create Projects → Save History
(All in single transaction)

NEW FLOW:
1. Parse & Validate (No transaction) 
2. Process in Batches (Separate transactions per batch)
3. Save Upload History (Independent transaction)
4. Rollback if needed (Optional)
```

## Migration Steps

### Step 1: Install New Service

```python
# Import new service alongside old one
from core_platform.services.finance.capex.aop_upload_service_improved import (
    ImprovedAOPUploadService
)

# For backward compatibility during transition
from core_platform.services.finance.capex.aop_upload_service import (
    AOPUploadService as LegacyAOPUploadService  
)
```

### Step 2: Update Router Integration

```python
# OLD IMPLEMENTATION
@router.post("/upload")
async def upload_aop_projects(
    file: UploadFile = File(...),
    # ... other params
):
    service = AOPUploadService(session)
    result = await service.upload_aop(
        file=file_content,
        filename=file.filename,
        account_id=current_user.account_id,
        user_id=current_user.id,
        workspace_id=workspace_id
    )
    
# NEW IMPLEMENTATION  
@router.post("/upload")
async def upload_aop_projects(
    file: UploadFile = File(...),
    enable_rollback: bool = Form(True),  # New parameter
    batch_size: int = Form(50),          # New parameter
    # ... other params
):
    service = ImprovedAOPUploadService(
        session, 
        batch_size=batch_size
    )
    result = await service.upload_aop(
        file=file_content,
        filename=file.filename,
        account_id=current_user.account_id,
        user_id=current_user.id,
        workspace_id=workspace_id,
        enable_rollback=enable_rollback    # New parameter
    )
```

### Step 3: Update Response Handling

```python
# NEW RESPONSE FORMAT includes additional fields
{
    "session_id": "upload_abc123def",      # NEW: Session tracking
    "success": true,
    "status": "SUCCESS",                   # SUCCESS|PARTIAL|FAILED
    "projects_created": 45,
    "projects_updated": 5,
    "projects_skipped": 2,
    "batches_processed": 5,               # NEW: Batch info
    "rollback_available": true,           # NEW: Rollback capability
    "processing_time": 12.5,
    "error_count": 2,
    "errors": ["Row 10: Invalid amount", "Row 25: Missing department"]
}
```

### Step 4: Feature Flag Implementation

For safe rollout, implement feature flag:

```python
# config/feature_flags.py
FEATURES = {
    "improved_aop_upload": {
        "enabled": False,  # Start with false
        "accounts": [],    # Specific accounts for testing
        "percentage": 0    # Gradual rollout percentage
    }
}

# In router
async def upload_aop_projects(...):
    if should_use_improved_upload(current_user.account_id):
        service = ImprovedAOPUploadService(session)
    else:
        service = LegacyAOPUploadService(session)
        
    result = await service.upload_aop(...)
```

## New Features Available

### 1. Session-Based Operations

```python
# Get upload session status
session_info = await service.get_upload_session("upload_abc123def")

# Rollback completed upload if needed
rollback_result = await service.rollback_upload(
    session_id="upload_abc123def",
    user_id=user.id,
    reason="Data quality issues found"
)
```

### 2. Batch Configuration

```python
# Small files - smaller batches for faster feedback
service = ImprovedAOPUploadService(session, batch_size=10)

# Large files - larger batches for efficiency  
service = ImprovedAOPUploadService(session, batch_size=100)

# Memory-constrained environments
service = ImprovedAOPUploadService(session, batch_size=25)
```

### 3. Enhanced Error Reporting

```python
# Detailed error analysis
result = await service.upload_aop(...)

if not result.success:
    error_analysis = {
        "validation_errors": [e for e in result.data['errors'] if 'validation' in e],
        "database_errors": [e for e in result.data['errors'] if 'database' in e],
        "batch_failures": result.data.get('batches_failed', 0)
    }
```

### 4. Progress Monitoring

```python
# For long-running uploads, monitor progress
upload_session = await service.start_upload_session(...)

while upload_session.stage != ProcessingStage.COMPLETED:
    progress = await service.get_upload_progress(upload_session.session_id)
    print(f"Progress: {progress['batches_completed']}/{progress['total_batches']}")
    await asyncio.sleep(1)
```

## Testing Strategy

### Phase 1: Unit Testing
```bash
# Run comprehensive test suite
pytest tests/services/finance/capex/test_aop_upload_service_improved.py -v

# Performance testing
pytest tests/services/finance/capex/test_aop_upload_performance.py -v
```

### Phase 2: Integration Testing
```bash
# Test with real data scenarios
pytest tests/integration/test_aop_upload_scenarios.py -v

# Compare results with legacy service
pytest tests/integration/test_upload_service_comparison.py -v
```

### Phase 3: Load Testing
```python
# Test with large files
async def test_large_file_upload():
    # 10,000 row CSV file
    result = await service.upload_aop(large_file_content, ...)
    assert result.success
    assert result.data['batches_processed'] > 50
```

## Rollout Plan

### Week 1-2: Development & Testing
- [ ] Deploy improved service alongside legacy
- [ ] Run comprehensive test suite
- [ ] Performance benchmarking
- [ ] Code review and documentation

### Week 3: Gradual Rollout
- [ ] Enable for test accounts only
- [ ] Monitor error rates and performance
- [ ] Collect user feedback
- [ ] Fix any issues found

### Week 4: Wider Rollout  
- [ ] Enable for 25% of uploads
- [ ] Monitor system metrics
- [ ] Compare success rates with legacy
- [ ] Adjust batch sizes if needed

### Week 5-6: Full Rollout
- [ ] Enable for all uploads
- [ ] Monitor for 1 week
- [ ] Document any operational changes
- [ ] Plan legacy service deprecation

## Monitoring & Alerting

### Key Metrics to Monitor

```python
# Success rate comparison
legacy_success_rate = get_upload_success_rate("legacy", date_range)
improved_success_rate = get_upload_success_rate("improved", date_range)

# Performance metrics
avg_processing_time_legacy = get_avg_processing_time("legacy")
avg_processing_time_improved = get_avg_processing_time("improved")

# Error rate analysis
error_trends = analyze_upload_errors(service_type="improved", days=7)
```

### Alerts to Set Up

1. **Upload Success Rate < 95%**: Immediate alert
2. **Average Processing Time > 30s**: Warning alert
3. **Rollback Rate > 5%**: Investigation needed
4. **Batch Failure Rate > 2%**: System health check

## Troubleshooting Guide

### Common Issues

#### 1. Batch Processing Failures
```python
# Check batch size configuration
if upload_errors_high():
    # Reduce batch size for stability
    service = ImprovedAOPUploadService(session, batch_size=25)
```

#### 2. Memory Usage High
```python
# For large files, use streaming processing
async def handle_large_upload(file_content, filename):
    if len(file_content) > 50_000_000:  # 50MB
        return await process_file_streaming(file_content, filename)
    else:
        return await service.upload_aop(...)
```

#### 3. Transaction Timeout
```python
# Increase session timeout for large batches
session.configure(
    bind=engine.execution_options(
        isolation_level="READ_COMMITTED",
        timeout=300  # 5 minutes
    )
)
```

## Rollback Scenarios

### When to Use Rollback

1. **Data Quality Issues**: Invalid data discovered after upload
2. **Business Rule Violations**: Projects violate business constraints  
3. **User Error**: Wrong file uploaded accidentally
4. **System Errors**: Partial upload with inconsistent state

### Rollback Process

```python
# Check if rollback is possible
can_rollback, reason = await service.rollback_manager.can_rollback(session)

if can_rollback:
    # Perform rollback
    rollback_result = await service.rollback_upload(
        session_id=session_id,
        user_id=user_id,
        reason="User requested rollback - wrong file uploaded"
    )
    
    if rollback_result.success:
        logger.info(f"Successfully rolled back upload {session_id}")
    else:
        logger.error(f"Rollback failed: {rollback_result.message}")
```

## Performance Optimization

### Batch Size Guidelines

| File Size | Record Count | Recommended Batch Size | Rationale |
|-----------|-------------|----------------------|-----------|
| < 1MB     | < 1,000     | 25-50                | Fast feedback |
| 1-10MB    | 1,000-10,000| 50-100               | Balanced performance |
| 10-50MB   | 10,000+     | 100-200              | Efficiency focus |
| > 50MB    | 50,000+     | 200-500              | Maximum throughput |

### Memory Optimization

```python
# For very large files, implement streaming
async def process_large_file_streaming(file_content, filename):
    batch_size = 1000  # Larger batches for efficiency
    
    async for batch in stream_file_in_batches(file_content, batch_size):
        batch_result = await process_batch(batch)
        
        # Clear memory after each batch
        del batch
        gc.collect()
```

## Migration Checklist

### Pre-Migration
- [ ] Review current upload patterns and volumes
- [ ] Set up monitoring and alerting
- [ ] Prepare rollback plan
- [ ] Train operations team on new features

### During Migration  
- [ ] Deploy with feature flag disabled
- [ ] Enable for test accounts
- [ ] Monitor key metrics
- [ ] Gradual rollout with monitoring

### Post-Migration
- [ ] Remove legacy service after 30 days
- [ ] Update documentation
- [ ] Optimize batch sizes based on real usage
- [ ] Plan future enhancements

## Support and Troubleshooting

For issues during migration:

1. **Check Logs**: Look for session IDs in upload logs
2. **Monitor Metrics**: Compare success rates between services
3. **Test Rollback**: Verify rollback functionality works
4. **Performance**: Monitor processing times and memory usage

Contact: Platform Engineering Team for technical issues