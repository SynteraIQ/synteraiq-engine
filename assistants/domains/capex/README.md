# CapEx Intake Agent

This module provides the CapEx Intake Agent for handling the ingestion, validation, storage, retrieval, and deletion of Annual Operating Plan (AOP) project data, primarily from Excel files, into the database.

## Purpose
- Ingest and process AOP data from Excel uploads.
- Validate data for required fields and business rules.
- Store valid projects in the database, scoped by account and organization.
- Retrieve and soft-delete AOP projects.

## Main Components

### `AOPProject`
A simple data class representing a single AOP project with:
- `department`
- `project_name`
- `budget_amount`
- `project_type`

### `IntakeAgent`
Encapsulates all CapEx intake logic:
- **`parse_aop_excel(file: UploadFile)`**: Parses and validates an uploaded Excel file, returning a list of valid projects.
- **`store_projects(projects, account_id, organization_id, created_by)`**: Stores validated projects in the database.
- **`get_aop_projects(account_id, organization_id, department=None)`**: Retrieves all active AOP projects, optionally filtered by department.
- **`delete_aop_project(project_id, account_id, organization_id)`**: Soft-deletes a project (marks as inactive).

### `create_intake_agent(db: Session)`
Factory function to instantiate the `IntakeAgent` with a database session.

## Usage Example

1. **Parse Excel File:**
   ```python
   agent = IntakeAgent(db)
   projects = agent.parse_aop_excel(uploaded_file)
   ```
2. **Store Projects:**
   ```python
   stored = agent.store_projects(projects, account_id, organization_id, created_by)
   ```
3. **Retrieve Projects:**
   ```python
   projects = agent.get_aop_projects(account_id, organization_id, department="IT")
   ```
4. **Delete Project:**
   ```python
   success = agent.delete_aop_project(project_id, account_id, organization_id)
   ```

## Validation Rules
- Required columns: `Department`, `Project Name`, `Budget Amount`, `Type`
- Department must be in the allowed set
- Budget amount must be positive
- Invalid rows are skipped with warnings

## Logging
- Warnings for invalid data
- Errors for exceptions
- Info logs for successful operations

## Multi-Tenancy
- All operations are scoped by `account_id` and `organization_id` for tenant isolation.

## Notes
- Projects are soft-deleted (not removed from DB, just marked inactive).
- Designed for integration with FastAPI endpoints for CapEx/AOP project management. 