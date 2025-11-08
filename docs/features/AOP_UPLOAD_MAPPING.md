# AOP Upload Mapping Revamp

## Objective

Provide a tenant-configurable mapping between the AOP upload spreadsheet and
our CapEx data model so that:

- Each customer can mirror their exact sheet layout without code changes.
- Upload validation, project views, exports, and budget summaries all read from
  the same single source of truth.
- The UI can surface the mapping transparently, allowing prospects to see how
  columns are interpreted and admins to adjust as needed.

## Current Pain Points

- Column mapping is hard-coded inside upload parsers and mappers, forcing code
  edits for every customer variation.
- The Projects/AOP views expose only a subset of fields, often out of the sheet
  order, leading to confusion when reconciling budgets.
- There is no self-service way to review or adjust the mapping, and validation
  errors reference internal field names instead of sheet headers.

## Proposed Solution

### 1. Centralized Mapping Store

- Introduce a `budget_upload_mappings` table (or JSON config service) with the
  following structure:

  | Column              | Type            | Notes                                      |
  |--------------------|-----------------|--------------------------------------------|
  | `id`               | UUID PK         |                                           |
  | `account_id`       | UUID            | Tenant scope (required)                    |
  | `workspace_id`     | UUID nullable   | Optional workspace-specific overrides      |
  | `version`          | Integer         | Increment on every change / rollback       |
  | `columns`          | JSONB           | Array of column definitions (see below)    |
  | `created_at`       | Timestamp       | Audit                                      |
  | `updated_at`       | Timestamp       | Audit                                      |
  | `created_by`       | UUID            | Audit                                      |
  | `updated_by`       | UUID            | Audit                                      |

- Column definition JSON (example):

  ```json
  {
    "sheet_header": "Project Number",
    "entity": "AOPProject",
    "field": "project_no",
    "type": "string",
    "required": true,
    "description": "Unique identifier in the uploaded sheet",
    "display_label": "Project No.",
    "format": "text",
    "example": "PRJ-001",
    "group": "project",
    "order": 1
  }
  ```

  Additional attributes (e.g., validation rules, enum options) can be appended
  as needed.

### 2. Metadata API

- `GET /api/v1/metadata/aop-upload-columns?account_id=…&workspace_id=…`
  - Returns the active mapping (array of column definitions) for the tenant.
  - Secured by RBAC; available to admins and UI consumers.
  - Optional `include=history` parameter to fetch previous versions.

- `PUT /api/v1/metadata/aop-upload-columns` (admin only)
  - Accepts a full mapping payload to replace/update the configuration.
  - Validates that `entity` + `field` values exist in our domain model (to avoid
    typos).
  - Automatically bumps `version` and writes audit entries.

### 3. Backend Usage

- **Upload Parser**: Load the mapping at runtime, enforce required columns,
  provide user-friendly error messages using `sheet_header` labels.
- **Project/AOP Mapper**: Iterate over the mapping to build the response:
  - For project-level fields (`group === "project"`), surface raw + `_display`.
  - For year-level fields (`group === "year"` or `fiscal_year`), build the
    nested rows in the exact column order.
- **Budget Allocation Summaries**: Align terminology and ordering with the
  mapping so the “Available Budget” column sits next to the sheet’s equivalent.
- **Export/Reports**: Use the same mapping to generate CSVs that match the
  uploaded format.

### 4. Frontend Integration

- **Navigation**: Combine “AOP Upload” and “Projects” under a single “AOP” menu.
  After a successful upload, redirect users to the Projects view with a toast
  and refreshed data.
- **Column Mapping UI**: Provide a read-only table (Phase 1) that lists the
  columns in order, including descriptions and required flags. In Phase 2,
  allow admins to edit, reorder, import/export the mapping.
- **Projects Grid**: Render columns exactly as defined in the mapping (labels,
  order, grouping). Each year row reflects the sheet columns, including new
  `reserved` and `allocated` values.
- **Details & Budgets**: When viewing a project or proposal, reuse the mapping
  labels so terminology stays consistent.

### 5. Versioning & Safety

- Keep prior mappings for rollback and audit. Consider soft-deleting old
  versions but preserving them for reference.
- When a mapping changes, trigger background validation to ensure past uploads
  still reconcile (optional but recommended).
- Provide diff views in the admin UI so users can compare changes before saving.

### 6. Rollout Plan

1. Document: finalize this design and agree on JSON schema.
2. Backend: create table, repository, and metadata endpoints.
3. Refactor upload parser + mappers to consume the centralized mapping.
4. Frontend: implement the new AOP section and mapping view.
5. QA: test with customer-specific sheets to confirm exact replication.
6. Documentation: update onboarding materials to point prospects to the mapping
   UI/API.

### 7. Open Questions

- Do we need workspace-level overrides or is account-level mapping sufficient?
- Should we support column-level transformations (e.g., conditional defaults,
  custom formatters) via the JSON, or keep those in code for now?
- How should we handle legacy columns that no longer exist in the sheet?

---

This document captures the baseline plan; implementation tickets can reference
each numbered section to track progress.
