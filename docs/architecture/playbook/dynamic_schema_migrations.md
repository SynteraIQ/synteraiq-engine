# Dynamic Schema Migrations & Entity Persistence

## The Critical Question

> "Entities are persisted and we need to think about migrations. How do we handle schema changes for dynamic entities?"

## Executive Summary

This document solves the migration challenge for dynamic entities:

**The Problem**:
- AI generates entity schemas (Invoice, Customer, etc.)
- Schemas are stored as JSON config
- But actual data needs real database tables
- When schema changes (add field, change type), how do we migrate existing data?

**The Solution**:
- **Hybrid Storage Strategy**: Real tables + JSONB for flexibility
- **Automated Migration System**: Schema changes → Auto-generate migrations
- **Schema Versioning**: Track versions, support multiple versions simultaneously
- **Zero-Downtime Migrations**: Blue-green deployment for entities
- **Backward Compatibility**: Old and new schemas coexist during transition

**Key Innovation**: **Entity schema changes are treated like code migrations, but auto-generated and executed**

---

## Table of Contents

1. [Storage Strategy Options](#storage-strategy-options)
2. [Recommended Hybrid Approach](#recommended-hybrid-approach)
3. [Schema Versioning](#schema-versioning)
4. [Migration Generation](#migration-generation)
5. [Migration Execution](#migration-execution)
6. [Zero-Downtime Strategy](#zero-downtime-strategy)
7. [Rollback & Recovery](#rollback--recovery)
8. [Data Preservation](#data-preservation)
9. [Implementation](#implementation)
10. [Examples](#examples)

---

## Storage Strategy Options

### **Option 1: Pure JSONB Storage** ❌

```sql
-- Single table for ALL entity data
CREATE TABLE entity_data (
    id UUID PRIMARY KEY,
    entity_name VARCHAR(100),  -- "invoice", "customer", etc.
    account_id UUID,
    data JSONB  -- All fields stored here
);

-- Example row:
{
    "id": "uuid-123",
    "entity_name": "invoice",
    "data": {
        "invoice_number": "INV-001",
        "amount": 250000,
        "customer_id": "uuid-456"
    }
}
```

**Pros**:
- ✅ Zero migrations (just update JSON)
- ✅ Extremely flexible
- ✅ Simple to implement

**Cons**:
- ❌ Slow queries (no indexes on JSONB fields)
- ❌ No foreign key constraints
- ❌ No type safety
- ❌ Complex queries (JSONB operators everywhere)
- ❌ Poor performance at scale
- ❌ Can't use standard SQL tools

**Verdict**: ❌ **NOT RECOMMENDED** - Too many limitations for production

---

### **Option 2: Pure Dynamic Tables** ⚠️

```sql
-- Create real table for each entity
CREATE TABLE dynamic_invoice (
    id UUID PRIMARY KEY,
    account_id UUID,
    workspace_id UUID,
    invoice_number VARCHAR(50),
    amount DECIMAL(15,2),
    customer_id UUID REFERENCES dynamic_customer(id),
    status VARCHAR(50),
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ
);

CREATE INDEX idx_invoice_customer ON dynamic_invoice(customer_id);
CREATE INDEX idx_invoice_status ON dynamic_invoice(status);
```

**Pros**:
- ✅ Fast queries (proper indexes)
- ✅ Foreign key constraints
- ✅ Type safety
- ✅ Standard SQL
- ✅ Works with existing tools

**Cons**:
- ⚠️ **Need migrations when schema changes**
- ⚠️ Complex to add fields dynamically
- ⚠️ Harder to version schemas

**Verdict**: ⚠️ **GOOD, but needs migration system**

---

### **Option 3: Hybrid Approach** ✅ RECOMMENDED

```sql
-- Hybrid: Core fields + JSONB for flexibility
CREATE TABLE dynamic_invoice (
    -- Platform fields (always present)
    id UUID PRIMARY KEY,
    account_id UUID NOT NULL,
    workspace_id UUID,
    created_by UUID REFERENCES users(id),
    updated_by UUID REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    is_deleted BOOLEAN DEFAULT FALSE,
    version INTEGER DEFAULT 1,  -- Schema version

    -- Core entity fields (from schema, versioned)
    invoice_number VARCHAR(50) NOT NULL,
    customer_id UUID REFERENCES dynamic_customer(id),
    amount DECIMAL(15,2) NOT NULL,
    outstanding_amount DECIMAL(15,2),
    status VARCHAR(50) DEFAULT 'open',
    invoice_date DATE,
    due_date DATE,

    -- Extended/custom fields (JSONB for flexibility)
    metadata JSONB DEFAULT '{}'::jsonb,

    -- Full-text search
    search_vector tsvector GENERATED ALWAYS AS (
        to_tsvector('english',
            COALESCE(invoice_number, '') || ' ' ||
            COALESCE(status, '')
        )
    ) STORED
);

-- Indexes
CREATE INDEX idx_invoice_account ON dynamic_invoice(account_id);
CREATE INDEX idx_invoice_workspace ON dynamic_invoice(workspace_id);
CREATE INDEX idx_invoice_customer ON dynamic_invoice(customer_id);
CREATE INDEX idx_invoice_status ON dynamic_invoice(status);
CREATE INDEX idx_invoice_dates ON dynamic_invoice(invoice_date, due_date);
CREATE INDEX idx_invoice_metadata ON dynamic_invoice USING gin(metadata);
CREATE INDEX idx_invoice_search ON dynamic_invoice USING gin(search_vector);

-- Constraints
ALTER TABLE dynamic_invoice ADD CONSTRAINT uq_invoice_number
    UNIQUE (account_id, invoice_number);
```

**Pros**:
- ✅ Fast queries (indexed core fields)
- ✅ Foreign key constraints
- ✅ Type safety for core fields
- ✅ Flexibility (metadata JSONB for custom fields)
- ✅ Migration strategy (version column)
- ✅ Full-text search
- ✅ Best of both worlds

**Cons**:
- ⚠️ Still need migrations for core field changes
- ⚠️ Need to decide core vs metadata fields

**Verdict**: ✅ **RECOMMENDED** - Production-ready balance

---

## Recommended Hybrid Approach

### **Field Classification**

When AI generates entity schema, fields are classified:

```python
# AI generates Invoice schema
entity_schema = {
    "name": "invoice",
    "fields": [
        # CORE FIELDS - Create real columns (fast queries, constraints)
        {
            "name": "invoice_number",
            "type": "string",
            "required": true,
            "unique": true,
            "storage": "column",  # Real column
            "indexed": true
        },
        {
            "name": "customer_id",
            "type": "uuid",
            "required": true,
            "foreign_key": "customer.id",
            "storage": "column",  # Real column (FK needs column)
            "indexed": true
        },
        {
            "name": "amount",
            "type": "decimal",
            "required": true,
            "storage": "column",  # Real column (used in queries)
            "indexed": false
        },
        {
            "name": "status",
            "type": "enum",
            "values": ["open", "paid", "overdue"],
            "storage": "column",  # Real column (filtered often)
            "indexed": true
        },

        # METADATA FIELDS - Store in JSONB (flexible, rarely queried)
        {
            "name": "payment_notes",
            "type": "text",
            "required": false,
            "storage": "metadata",  # JSONB
            "indexed": false
        },
        {
            "name": "custom_reference",
            "type": "string",
            "required": false,
            "storage": "metadata",  # JSONB
            "indexed": false
        }
    ]
}
```

**Classification Rules**:
```python
def classify_field_storage(field):
    """Determine if field should be column or metadata"""

    # MUST be column:
    if field.get('required'):
        return 'column'
    if field.get('unique'):
        return 'column'
    if field.get('foreign_key'):
        return 'column'  # FK requires real column
    if field.get('indexed'):
        return 'column'
    if field.get('type') in ['enum']:
        return 'column'  # Fast filtering

    # Core business fields (heuristic)
    core_field_names = [
        'name', 'email', 'phone', 'address',
        'number', 'code', 'id', 'date', 'time',
        'amount', 'quantity', 'price', 'total',
        'status', 'type', 'category'
    ]
    if any(keyword in field['name'].lower() for keyword in core_field_names):
        return 'column'

    # Default: metadata (flexible)
    return 'metadata'
```

---

## Schema Versioning

### **Version Tracking**

```python
class EntitySchemaVersion(BaseEntity):
    """
    Track schema versions for dynamic entities.

    When entity schema changes, new version is created.
    Multiple versions can coexist during migration.
    """
    __tablename__ = "entity_schema_versions"

    # Which entity?
    entity_registry_id = Column(
        UUID,
        ForeignKey('entity_registry.id'),
        nullable=False
    )

    # Version info
    version = Column(
        Integer,
        nullable=False,
        comment="Schema version (1, 2, 3, ...)"
    )

    version_string = Column(
        String(20),
        nullable=False,
        comment="Semantic version (1.0.0, 1.1.0, 2.0.0)"
    )

    # Schema definition
    schema = Column(
        JSON,
        nullable=False,
        comment="Complete schema for this version"
    )

    # Migration
    migration_from_version = Column(
        Integer,
        nullable=True,
        comment="Which version this migrates from"
    )

    migration_sql = Column(
        Text,
        nullable=True,
        comment="Auto-generated SQL to migrate from previous version"
    )

    migration_python = Column(
        Text,
        nullable=True,
        comment="Custom Python code for complex migrations"
    )

    # Status
    status = Column(
        String(20),
        nullable=False,
        default='draft',
        comment="draft, testing, active, deprecated"
    )

    # Activation
    activated_at = Column(DateTime, nullable=True)
    deprecated_at = Column(DateTime, nullable=True)

    # Metadata
    change_summary = Column(Text, comment="What changed in this version")
    created_by = Column(UUID, ForeignKey('users.id'))
    created_at = Column(DateTime, default=datetime.utcnow)

    # Constraints
    __table_args__ = (
        UniqueConstraint('entity_registry_id', 'version'),
        Index('ix_schema_version_entity', 'entity_registry_id', 'version'),
    )
```

### **Version Lifecycle**

```
Version 1.0.0 (active)
    ↓
Admin edits schema (add field "tax_amount")
    ↓
Version 1.1.0 (draft) created
    ↓
Migration generated: ALTER TABLE dynamic_invoice ADD COLUMN tax_amount DECIMAL(15,2)
    ↓
Admin tests in staging
    ↓
Admin activates v1.1.0
    ↓
Migration executed
    ↓
Version 1.1.0 (active)
Version 1.0.0 (deprecated) - still readable for backward compat
```

---

## Migration Generation

### **Automatic Migration Detection**

```python
class MigrationGenerator:
    """
    Auto-generate database migrations when entity schema changes.

    Detects:
    - Added fields → ALTER TABLE ADD COLUMN
    - Removed fields → ALTER TABLE DROP COLUMN (with safety checks)
    - Changed types → ALTER TABLE ALTER COLUMN
    - Added indexes → CREATE INDEX
    - Changed constraints → ALTER TABLE
    """

    def generate_migration(
        self,
        entity_name: str,
        old_version: EntitySchemaVersion,
        new_version: EntitySchemaVersion
    ) -> Migration:
        """Generate migration from old to new schema"""

        old_schema = old_version.schema
        new_schema = new_version.schema

        # Detect changes
        changes = self._detect_changes(old_schema, new_schema)

        # Generate SQL
        migration_sql = []

        # Added fields
        for field in changes['added_fields']:
            if field['storage'] == 'column':
                migration_sql.append(
                    self._generate_add_column_sql(entity_name, field)
                )

        # Removed fields
        for field in changes['removed_fields']:
            if field['storage'] == 'column':
                # Safety: Only drop if no data or explicitly approved
                migration_sql.append(
                    self._generate_drop_column_sql(entity_name, field)
                )

        # Changed fields
        for field in changes['changed_fields']:
            migration_sql.append(
                self._generate_alter_column_sql(entity_name, field)
            )

        # Indexes
        for index in changes['added_indexes']:
            migration_sql.append(
                self._generate_create_index_sql(entity_name, index)
            )

        # Constraints
        for constraint in changes['added_constraints']:
            migration_sql.append(
                self._generate_add_constraint_sql(entity_name, constraint)
            )

        return Migration(
            entity_name=entity_name,
            from_version=old_version.version,
            to_version=new_version.version,
            sql="\n\n".join(migration_sql),
            changes=changes
        )

    def _generate_add_column_sql(self, table_name: str, field: dict) -> str:
        """Generate ALTER TABLE ADD COLUMN statement"""

        col_name = field['name']
        col_type = self._map_type_to_sql(field['type'])

        sql = f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"

        # Default value
        if 'default' in field:
            default = field['default']
            if field['type'] == 'string':
                sql += f" DEFAULT '{default}'"
            else:
                sql += f" DEFAULT {default}"

        # Nullable
        if field.get('required', False):
            sql += " NOT NULL"

        # Add index if needed
        if field.get('indexed', False):
            index_sql = f"CREATE INDEX idx_{table_name}_{col_name} ON {table_name}({col_name})"
            return f"{sql};\n{index_sql}"

        return sql + ";"

    def _generate_drop_column_sql(self, table_name: str, field: dict) -> str:
        """Generate ALTER TABLE DROP COLUMN with safety checks"""

        col_name = field['name']

        # Safety: Check if column has data
        check_sql = f"""
-- Safety check: Ensure column is empty before dropping
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM {table_name}
        WHERE {col_name} IS NOT NULL
        LIMIT 1
    ) THEN
        RAISE EXCEPTION 'Cannot drop column {col_name}: contains data';
    END IF;
END $$;

ALTER TABLE {table_name} DROP COLUMN {col_name};
"""
        return check_sql

    def _generate_alter_column_sql(self, table_name: str, field: dict) -> str:
        """Generate ALTER TABLE ALTER COLUMN for type changes"""

        col_name = field['name']
        old_type = field['old_type']
        new_type = field['new_type']

        sql_type = self._map_type_to_sql(new_type)

        # Type conversion
        sql = f"ALTER TABLE {table_name} ALTER COLUMN {col_name} TYPE {sql_type}"

        # Add USING clause for explicit conversion
        if old_type != new_type:
            using_clause = self._generate_using_clause(old_type, new_type, col_name)
            if using_clause:
                sql += f" USING {using_clause}"

        return sql + ";"

    def _map_type_to_sql(self, field_type: str) -> str:
        """Map entity field type to PostgreSQL type"""

        type_map = {
            'string': 'VARCHAR(255)',
            'text': 'TEXT',
            'integer': 'INTEGER',
            'decimal': 'DECIMAL(15,2)',
            'boolean': 'BOOLEAN',
            'date': 'DATE',
            'datetime': 'TIMESTAMPTZ',
            'uuid': 'UUID',
            'enum': 'VARCHAR(50)',
            'json': 'JSONB'
        }

        return type_map.get(field_type, 'TEXT')
```

### **Migration Preview**

```python
# Admin edits Invoice schema: adds "tax_amount" field

old_schema = {
    "fields": [
        {"name": "invoice_number", "type": "string"},
        {"name": "amount", "type": "decimal"}
    ]
}

new_schema = {
    "fields": [
        {"name": "invoice_number", "type": "string"},
        {"name": "amount", "type": "decimal"},
        {"name": "tax_amount", "type": "decimal", "default": 0}  # NEW
    ]
}

# System generates migration:
migration = MigrationGenerator.generate_migration(
    entity_name="invoice",
    old_version=v1,
    new_version=v2
)

print(migration.sql)
```

**Output**:
```sql
-- Migration: invoice v1.0.0 → v1.1.0
-- Changes: Added field 'tax_amount'

ALTER TABLE dynamic_invoice
ADD COLUMN tax_amount DECIMAL(15,2) DEFAULT 0;

-- Update existing rows to have default value
UPDATE dynamic_invoice
SET tax_amount = 0
WHERE tax_amount IS NULL;
```

---

## Migration Execution

### **Execution Flow**

```python
class MigrationExecutor:
    """
    Execute entity schema migrations safely.

    Features:
    - Transaction-wrapped execution
    - Automatic rollback on error
    - Progress tracking
    - Validation before/after
    """

    def execute_migration(
        self,
        migration: Migration,
        dry_run: bool = False
    ) -> MigrationResult:
        """Execute entity migration"""

        if dry_run:
            # Validate SQL but don't execute
            return self._validate_migration(migration)

        try:
            # Start transaction
            with db.begin():

                # Pre-migration validation
                self._validate_before_migration(migration)

                # Execute SQL
                for statement in migration.sql.split(';'):
                    if statement.strip():
                        logger.info(f"Executing: {statement}")
                        db.execute(text(statement))

                # Post-migration validation
                self._validate_after_migration(migration)

                # Update schema version
                self._update_schema_version(migration)

                # Commit transaction
                db.commit()

                return MigrationResult(
                    success=True,
                    message="Migration completed successfully"
                )

        except Exception as e:
            # Automatic rollback on error
            db.rollback()

            logger.error(f"Migration failed: {e}")

            return MigrationResult(
                success=False,
                error=str(e),
                rollback_performed=True
            )

    def _validate_before_migration(self, migration: Migration):
        """Ensure database is in expected state"""

        # Check current schema version
        current_version = get_current_schema_version(migration.entity_name)

        if current_version != migration.from_version:
            raise MigrationError(
                f"Version mismatch: expected v{migration.from_version}, "
                f"found v{current_version}"
            )

        # Check table exists
        table_name = f"dynamic_{migration.entity_name}"
        if not table_exists(table_name):
            raise MigrationError(f"Table {table_name} does not exist")

    def _validate_after_migration(self, migration: Migration):
        """Ensure migration succeeded"""

        # Check new columns exist
        for field in migration.changes.get('added_fields', []):
            if field['storage'] == 'column':
                if not column_exists(migration.entity_name, field['name']):
                    raise MigrationError(
                        f"Column {field['name']} not created"
                    )

        # Check data integrity
        # (e.g., ensure no NULLs in required fields)
```

### **Migration UI**

```
┌─────────────────────────────────────────────────────────────┐
│  Migrate Invoice Entity: v1.0.0 → v1.1.0                   │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Changes:                                                    │
│  ✅ Added field: tax_amount (DECIMAL)                       │
│  ✅ Added index: idx_invoice_tax_amount                     │
│                                                              │
│  Migration SQL:                                             │
│  ┌────────────────────────────────────────────────────────┐ │
│  │ ALTER TABLE dynamic_invoice                            │ │
│  │ ADD COLUMN tax_amount DECIMAL(15,2) DEFAULT 0;         │ │
│  │                                                         │ │
│  │ CREATE INDEX idx_invoice_tax_amount                    │ │
│  │ ON dynamic_invoice(tax_amount);                        │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
│  Affected Rows: ~1,245 invoices                             │
│  Estimated Duration: < 1 second                              │
│                                                              │
│  [ Dry Run ]  [ Execute ]  [ Cancel ]                       │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## Zero-Downtime Strategy

### **Blue-Green Deployment for Entities**

```
CURRENT STATE (Blue):
├── dynamic_invoice (v1.0.0)
│   └── Columns: id, invoice_number, amount, status
└── Application reads from v1.0.0

MIGRATION PHASE (Blue + Green):
├── dynamic_invoice (v1.0.0) - Still active
│   └── Old application still using this
│
├── dynamic_invoice_v2 (v1.1.0) - New table
│   └── Columns: id, invoice_number, amount, status, tax_amount
│
├── Write to BOTH tables (dual-write)
└── Read from v1.0.0 (blue)

CUTOVER:
├── Switch reads to v1.1.0 (green)
├── Stop dual-write
└── Drop old v1.0.0 table after grace period

NEW STATE (Green):
└── dynamic_invoice (v1.1.0)
    └── Application uses v1.1.0
```

**Implementation**:

```python
class ZeroDowntimeMigration:
    """
    Execute migrations without downtime using blue-green strategy.

    Phases:
    1. Create new version table
    2. Copy existing data
    3. Dual-write to both versions
    4. Cutover reads to new version
    5. Drop old version
    """

    def execute_zero_downtime(
        self,
        entity_name: str,
        old_version: int,
        new_version: int
    ):
        """Execute migration with zero downtime"""

        # Phase 1: Create new version table
        self._create_new_version_table(entity_name, new_version)

        # Phase 2: Copy existing data
        self._copy_data(entity_name, old_version, new_version)

        # Phase 3: Enable dual-write
        self._enable_dual_write(entity_name, old_version, new_version)

        # Wait for validation
        time.sleep(60)  # Monitor for errors

        # Phase 4: Cutover reads
        self._cutover_reads(entity_name, new_version)

        # Phase 5: Disable dual-write
        self._disable_dual_write(entity_name)

        # Phase 6: Drop old table (after grace period)
        schedule_task(
            task=self._drop_old_version,
            args=(entity_name, old_version),
            delay_hours=24  # 24-hour grace period
        )

    def _create_new_version_table(self, entity_name: str, version: int):
        """Create new table for version"""

        new_table = f"dynamic_{entity_name}_v{version}"
        schema = get_schema_version(entity_name, version)

        # Generate CREATE TABLE
        create_sql = SchemaGenerator.generate_create_table(new_table, schema)
        db.execute(create_sql)

    def _copy_data(self, entity_name: str, old_ver: int, new_ver: int):
        """Copy data from old to new version"""

        old_table = f"dynamic_{entity_name}_v{old_ver}"
        new_table = f"dynamic_{entity_name}_v{new_ver}"

        # Get common columns
        old_cols = get_table_columns(old_table)
        new_cols = get_table_columns(new_table)
        common_cols = set(old_cols) & set(new_cols)

        # Copy data
        copy_sql = f"""
        INSERT INTO {new_table} ({', '.join(common_cols)})
        SELECT {', '.join(common_cols)}
        FROM {old_table}
        """

        db.execute(copy_sql)

    def _enable_dual_write(self, entity_name: str, old_ver: int, new_ver: int):
        """Enable writing to both versions"""

        # Update entity registry
        entity_reg = EntityRegistry.get_by_name(entity_name)
        entity_reg.dual_write_enabled = True
        entity_reg.dual_write_versions = [old_ver, new_ver]
        db.commit()

        # DynamicEntityService automatically writes to both
```

---

## Rollback & Recovery

### **Rollback Strategy**

```python
class MigrationRollback:
    """
    Rollback failed migrations.

    Strategies:
    1. Transaction rollback (automatic for single transaction)
    2. Restore from backup
    3. Reverse migration
    """

    def rollback_migration(
        self,
        migration: Migration,
        strategy: str = 'reverse'
    ):
        """Rollback migration"""

        if strategy == 'reverse':
            # Generate reverse migration
            reverse_sql = self._generate_reverse_migration(migration)

            # Execute
            with db.begin():
                db.execute(reverse_sql)
                self._revert_schema_version(migration)
                db.commit()

        elif strategy == 'restore_backup':
            # Restore from pre-migration backup
            self._restore_from_backup(migration.entity_name)

        elif strategy == 'recreate':
            # Drop table and recreate from old schema
            self._recreate_from_old_schema(migration)

    def _generate_reverse_migration(self, migration: Migration) -> str:
        """Generate SQL to reverse migration"""

        reverse_sql = []

        # Reverse added columns
        for field in migration.changes.get('added_fields', []):
            if field['storage'] == 'column':
                table_name = f"dynamic_{migration.entity_name}"
                reverse_sql.append(
                    f"ALTER TABLE {table_name} DROP COLUMN {field['name']};"
                )

        # Reverse removed columns (restore from backup)
        # ... (more complex)

        return "\n".join(reverse_sql)
```

### **Backup Before Migration**

```python
class MigrationBackup:
    """Create backups before migrations"""

    def create_pre_migration_backup(self, entity_name: str):
        """Backup table before migration"""

        table_name = f"dynamic_{entity_name}"
        backup_name = f"{table_name}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Create backup table
        backup_sql = f"""
        CREATE TABLE {backup_name} AS
        SELECT * FROM {table_name};
        """

        db.execute(backup_sql)

        # Store backup metadata
        MigrationBackup.create(
            entity_name=entity_name,
            backup_table=backup_name,
            created_at=datetime.utcnow(),
            retention_days=7
        )
```

---

## Data Preservation

### **Handling Schema Changes**

```python
# Example: Changing field type from string to integer

# OLD SCHEMA
{
    "name": "priority",
    "type": "string",  # "high", "medium", "low"
}

# NEW SCHEMA
{
    "name": "priority",
    "type": "integer",  # 1, 2, 3
}

# Migration needs data transformation
migration_sql = """
-- Step 1: Add new column
ALTER TABLE dynamic_task
ADD COLUMN priority_new INTEGER;

-- Step 2: Transform data
UPDATE dynamic_task
SET priority_new = CASE
    WHEN priority = 'high' THEN 1
    WHEN priority = 'medium' THEN 2
    WHEN priority = 'low' THEN 3
    ELSE 2
END;

-- Step 3: Drop old column
ALTER TABLE dynamic_task DROP COLUMN priority;

-- Step 4: Rename new column
ALTER TABLE dynamic_task RENAME COLUMN priority_new TO priority;
"""
```

### **Custom Migration Code**

For complex transformations:

```python
class CustomMigration:
    """Custom migration logic for complex transformations"""

    @migration_handler("invoice", from_version=1, to_version=2)
    def migrate_invoice_v1_to_v2(self, entity_data: dict) -> dict:
        """
        Custom transformation: Split 'amount' into 'subtotal' and 'tax'

        v1: amount = 1180 (inclusive of tax)
        v2: subtotal = 1000, tax_amount = 180
        """

        # Get old amount
        total_amount = entity_data['amount']

        # Calculate tax (18%)
        tax_rate = 0.18
        subtotal = total_amount / (1 + tax_rate)
        tax_amount = total_amount - subtotal

        # Return transformed data
        return {
            **entity_data,
            'subtotal': round(subtotal, 2),
            'tax_amount': round(tax_amount, 2),
            # Keep old 'amount' for backward compat
            'amount': total_amount
        }
```

---

## Implementation

### **Complete Migration System**

```python
# 1. Admin edits Invoice schema in UI
new_schema = {
    "name": "invoice",
    "fields": [
        {"name": "invoice_number", "type": "string"},
        {"name": "amount", "type": "decimal"},
        {"name": "tax_amount", "type": "decimal", "default": 0}  # NEW FIELD
    ]
}

# 2. System detects changes
old_version = EntitySchemaVersion.get_active("invoice")
changes = MigrationGenerator.detect_changes(old_version.schema, new_schema)

# 3. Create new version
new_version = EntitySchemaVersion.create(
    entity_registry_id=invoice_entity.id,
    version=old_version.version + 1,
    version_string="1.1.0",
    schema=new_schema,
    migration_from_version=old_version.version,
    change_summary="Added tax_amount field",
    status='draft'
)

# 4. Generate migration
migration = MigrationGenerator.generate_migration(
    entity_name="invoice",
    old_version=old_version,
    new_version=new_version
)

# Store migration SQL
new_version.migration_sql = migration.sql
db.commit()

# 5. Admin reviews migration in UI
# (Shows SQL, affected rows, estimated time)

# 6. Admin runs dry run
result = MigrationExecutor.execute_migration(migration, dry_run=True)
# Returns: "Migration valid, would add 1 column"

# 7. Admin executes migration
result = MigrationExecutor.execute_migration(migration, dry_run=False)
# Executes: ALTER TABLE dynamic_invoice ADD COLUMN tax_amount...

# 8. Activate new version
new_version.status = 'active'
new_version.activated_at = datetime.utcnow()
old_version.status = 'deprecated'
old_version.deprecated_at = datetime.utcnow()
db.commit()

# 9. Update entity registry
invoice_entity.entity_schema = new_schema
invoice_entity.version = "1.1.0"
db.commit()

# DONE! Invoice entity now has tax_amount field
# All existing invoices have tax_amount = 0 (default)
# New invoices can set tax_amount
```

---

## Examples

### **Example 1: Add Field**

```yaml
# Change: Add "payment_method" field to Invoice

# Before (v1.0.0)
fields:
  - name: invoice_number
  - name: amount

# After (v1.1.0)
fields:
  - name: invoice_number
  - name: amount
  - name: payment_method  # NEW
    type: enum
    values: [bank_transfer, upi, cheque]
    default: bank_transfer

# Generated Migration:
```

```sql
-- Migration: invoice v1.0.0 → v1.1.0
ALTER TABLE dynamic_invoice
ADD COLUMN payment_method VARCHAR(50) DEFAULT 'bank_transfer';

-- Set default for existing rows
UPDATE dynamic_invoice
SET payment_method = 'bank_transfer'
WHERE payment_method IS NULL;
```

**Impact**:
- ✅ Zero downtime (column added with default)
- ✅ Existing data preserved
- ✅ New field available immediately

---

### **Example 2: Change Field Type**

```yaml
# Change: Convert status from string to enum with validation

# Before (v1.0.0)
status:
  type: string  # Any string allowed

# After (v2.0.0)
status:
  type: enum
  values: [draft, open, paid, overdue, cancelled]

# Generated Migration:
```

```sql
-- Migration: invoice v1.0.0 → v2.0.0

-- Step 1: Add new column
ALTER TABLE dynamic_invoice
ADD COLUMN status_new VARCHAR(50);

-- Step 2: Migrate data with validation
UPDATE dynamic_invoice
SET status_new = CASE
    WHEN LOWER(status) IN ('draft', 'open', 'paid', 'overdue', 'cancelled')
        THEN LOWER(status)
    ELSE 'draft'  -- Default for invalid values
END;

-- Step 3: Drop old column
ALTER TABLE dynamic_invoice DROP COLUMN status;

-- Step 4: Rename new column
ALTER TABLE dynamic_invoice RENAME COLUMN status_new TO status;

-- Step 5: Add check constraint
ALTER TABLE dynamic_invoice
ADD CONSTRAINT chk_invoice_status
CHECK (status IN ('draft', 'open', 'paid', 'overdue', 'cancelled'));
```

**Impact**:
- ⚠️ Requires validation of existing data
- ⚠️ May need custom transformation
- ✅ Data integrity improved

---

### **Example 3: Remove Field (Deprecated)**

```yaml
# Change: Remove deprecated "old_reference" field

# Before (v1.0.0)
fields:
  - name: invoice_number
  - name: old_reference  # Deprecated, not used anymore

# After (v1.1.0)
fields:
  - name: invoice_number
  # old_reference removed

# Generated Migration:
```

```sql
-- Migration: invoice v1.0.0 → v1.1.0

-- Safety check: Ensure column is unused
DO $$
BEGIN
    -- Check if any rows have non-null values
    IF EXISTS (
        SELECT 1 FROM dynamic_invoice
        WHERE old_reference IS NOT NULL
        LIMIT 1
    ) THEN
        RAISE EXCEPTION 'Cannot drop column old_reference: contains data. Please archive or migrate first.';
    END IF;
END $$;

-- Drop column
ALTER TABLE dynamic_invoice DROP COLUMN old_reference;
```

**Impact**:
- ⚠️ Requires safety check
- ⚠️ May need data archival first
- ✅ Prevents accidental data loss

---

## Summary

### **Migration Strategy**

| Aspect | Approach |
|--------|----------|
| **Storage** | Hybrid (real columns + JSONB metadata) |
| **Versioning** | Semantic versioning (1.0.0, 1.1.0, 2.0.0) |
| **Migration Generation** | Automatic from schema diff |
| **Execution** | Transaction-wrapped with validation |
| **Downtime** | Zero (blue-green for breaking changes) |
| **Rollback** | Automatic transaction rollback + reverse migrations |
| **Data Safety** | Pre-migration backups + validation checks |

### **Answer to Your Question**

**Q: "Entities are persisted and we need to think about migrations"**

**A: YES, and here's the complete solution:**

1. ✅ **Real Tables**: Entities stored in proper PostgreSQL tables (fast, indexed, constrained)
2. ✅ **Hybrid Storage**: Core fields in columns, flexible fields in JSONB
3. ✅ **Auto-Migration**: Schema changes → Auto-generate ALTER TABLE statements
4. ✅ **Versioning**: Track schema versions, support multiple versions
5. ✅ **Zero-Downtime**: Blue-green deployment for breaking changes
6. ✅ **Safety**: Backups, validation, transaction rollback
7. ✅ **Flexibility**: Custom migration code for complex transformations

**Key Insight**:
> Dynamic entities + automated migrations = Best of both worlds (flexibility + production quality)

---

**Should I create the implementation code for the migration system?** (MigrationGenerator, MigrationExecutor, etc.)