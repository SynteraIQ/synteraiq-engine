# Finance Configuration

This directory contains configuration files for the finance module, particularly for handling Excel/CSV uploads.

## Files

### aop_column_mapping.json
Main configuration file for AOP (Annual Operating Plan) Excel upload column mappings. This file defines:
- Column name aliases (different variations of column names)
- Required vs optional fields
- Data types and validation rules
- Enum value mappings
- Year pattern recognition
- Currency formatting rules

### column_mapping_loader.py
Python module to load and manage column configurations. Features:
- Load configurations from JSON/YAML files
- Support for account-specific configurations
- Caching for performance
- Future support for database-stored configs

## Usage

### Current Implementation
Currently, the `aop_upload_service.py` has the column mappings hardcoded. This was done for rapid development but should be refactored to use the config loader.

### Recommended Future Implementation
```python
from assistants.finance.config.column_mapping_loader import ColumnMappingLoader

class AOPUploadService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.config_loader = ColumnMappingLoader(session)
        
    async def upload_aop(self, file: bytes, filename: str, account_id: UUID, ...):
        # Load configuration
        config = await self.config_loader.load_mapping(account_id, "aop_column_mapping")
        column_mapping = config.get("column_mapping", {})
        
        # Use the loaded mapping instead of hardcoded COLUMN_MAPPING
        ...
```

## Benefits of Using Config Files

1. **Maintainability**: Easier to update column mappings without code changes
2. **Account Customization**: Different accounts can have different mappings
3. **Version Control**: Track changes to mappings separately from code
4. **Runtime Updates**: Can reload configs without restarting the service
5. **Validation**: JSON schema validation ensures config correctness

## Updating Column Mappings

To add new column aliases or update existing ones:

1. Edit `aop_column_mapping.json`
2. Add the new aliases to the appropriate field's `aliases` array
3. Test with sample files to ensure the new aliases are recognized
4. No code deployment needed (once refactored to use config loader)

## Account-Specific Configurations

The system supports account-specific configurations:
- File naming: `aop_column_mapping_{account_id}.json`
- Priority: Account-specific > Default config
- Use case: When different customers have unique Excel formats

## TODO

- [ ] Refactor `aop_upload_service.py` to use `ColumnMappingLoader`
- [ ] Add validation for config file structure
- [ ] Create UI for managing column mappings
- [ ] Add database table for storing account-specific configs
- [ ] Add unit tests for config loader