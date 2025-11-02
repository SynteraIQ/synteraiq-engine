# Entity List & Detail Views

**Problem**: Auto-generated entity views often look like generic database tables. Need native, domain-specific UIs.

**Solution**: Comprehensive UI schemas that define how entities appear in list and detail views.

---

## 1. Design Philosophy

### Generic CRUD UI ❌
```
┌─────────────────────────────────────┐
│ Invoices                         [+]│
├─────────────────────────────────────┤
│ ID    | Amount | Status | Date     │
│ uuid1 | 50000  | open   | 2025-... │
│ uuid2 | 75000  | paid   | 2025-... │
└─────────────────────────────────────┘
```

### Native, Domain-Specific UI ✅
```
┌────────────────────────────────────────────┐
│ 💰 Receivables - Invoices          [+ New]│
├────────────────────────────────────────────┤
│ ⚠️  INV-2025-001          ₹5,00,000       │
│     ABC Corp · Overdue by 15 days         │
│     [Send Reminder] [Escalate]            │
│                                            │
│ ✅  INV-2025-002          ₹7,50,000       │
│     XYZ Ltd · Paid on 2025-01-20          │
└────────────────────────────────────────────┘
```

---

## 2. UI Schema Structure

Each entity has a `ui_schema` defining its appearance:

```json
{
  "entity_name": "invoice",
  "display_name": "Invoice",
  "display_name_plural": "Invoices",
  "icon": "📄",

  "list_view": {
    "layout": "card",
    "columns": [
      {
        "field": "invoice_number",
        "label": "Invoice #",
        "type": "text",
        "width": "150px",
        "sortable": true,
        "searchable": true,
        "primary": true
      },
      {
        "field": "customer_name",
        "label": "Customer",
        "type": "reference",
        "reference_entity": "customer",
        "display_field": "name",
        "width": "200px",
        "sortable": true
      },
      {
        "field": "amount",
        "label": "Amount",
        "type": "currency",
        "format": "INR",
        "width": "120px",
        "sortable": true,
        "align": "right"
      },
      {
        "field": "status",
        "label": "Status",
        "type": "status_badge",
        "width": "100px",
        "status_colors": {
          "open": "blue",
          "overdue": "red",
          "paid": "green",
          "partially_paid": "orange"
        }
      },
      {
        "field": "days_overdue",
        "label": "Overdue",
        "type": "computed",
        "compute": "if(status == 'overdue', datediff(today, due_date), null)",
        "format": "{value} days",
        "width": "100px",
        "conditional_color": {
          ">30": "red",
          ">15": "orange",
          ">0": "yellow"
        }
      },
      {
        "field": "due_date",
        "label": "Due Date",
        "type": "date",
        "format": "DD MMM YYYY",
        "width": "120px",
        "sortable": true
      }
    ],

    "default_sort": {
      "field": "due_date",
      "direction": "asc"
    },

    "filters": [
      {
        "id": "status",
        "label": "Status",
        "field": "status",
        "type": "select",
        "options": [
          {"value": "open", "label": "Open"},
          {"value": "overdue", "label": "Overdue"},
          {"value": "paid", "label": "Paid"}
        ]
      },
      {
        "id": "amount_range",
        "label": "Amount",
        "field": "amount",
        "type": "range",
        "min": 0,
        "max": 10000000,
        "step": 100000
      },
      {
        "id": "customer",
        "label": "Customer",
        "field": "customer_id",
        "type": "autocomplete",
        "source": "dynamic/customer",
        "display_field": "name"
      }
    ],

    "row_actions": [
      {
        "id": "view",
        "label": "View Details",
        "icon": "👁️",
        "action": "navigate",
        "route": "/receivables/invoices/{id}"
      },
      {
        "id": "send_reminder",
        "label": "Send Reminder",
        "icon": "📧",
        "action": "workflow",
        "workflow_type": "send_reminder",
        "condition": "status in ['open', 'overdue']",
        "confirm": {
          "title": "Send Payment Reminder",
          "message": "Send a payment reminder to {customer_name}?"
        }
      },
      {
        "id": "mark_paid",
        "label": "Mark as Paid",
        "icon": "✅",
        "action": "update_status",
        "new_status": "paid",
        "condition": "status != 'paid'",
        "requires_permission": "invoice:update_status"
      },
      {
        "id": "escalate",
        "label": "Escalate",
        "icon": "⚠️",
        "action": "workflow",
        "workflow_type": "escalation",
        "condition": "status == 'overdue' and days_overdue > 30"
      }
    ],

    "bulk_actions": [
      {
        "id": "bulk_reminder",
        "label": "Send Reminders",
        "icon": "📧",
        "action": "bulk_workflow",
        "workflow_type": "send_reminder",
        "max_selection": 50
      },
      {
        "id": "export",
        "label": "Export to Excel",
        "icon": "📊",
        "action": "export",
        "format": "xlsx"
      }
    ],

    "empty_state": {
      "icon": "📄",
      "title": "No invoices found",
      "message": "Create your first invoice to get started",
      "action": {
        "label": "Create Invoice",
        "type": "modal",
        "form": "invoice_create"
      }
    }
  },

  "detail_view": {
    "layout": "tabs",
    "header": {
      "title_field": "invoice_number",
      "subtitle_fields": ["customer_name", "status"],
      "status_field": "status",
      "actions": [
        {
          "id": "edit",
          "label": "Edit",
          "icon": "✏️",
          "action": "modal",
          "form": "invoice_edit",
          "requires_permission": "invoice:edit"
        },
        {
          "id": "send_reminder",
          "label": "Send Reminder",
          "icon": "📧",
          "action": "workflow",
          "workflow_type": "send_reminder",
          "condition": "status in ['open', 'overdue']"
        },
        {
          "id": "delete",
          "label": "Delete",
          "icon": "🗑️",
          "action": "delete",
          "confirm": true,
          "requires_permission": "invoice:delete",
          "style": "danger"
        }
      ]
    },

    "tabs": [
      {
        "id": "overview",
        "label": "Overview",
        "icon": "📋",
        "sections": [
          {
            "id": "basic_info",
            "title": "Invoice Details",
            "layout": "two_column",
            "fields": [
              {
                "field": "invoice_number",
                "label": "Invoice Number",
                "type": "text",
                "readonly": true
              },
              {
                "field": "invoice_date",
                "label": "Invoice Date",
                "type": "date",
                "format": "DD MMM YYYY"
              },
              {
                "field": "due_date",
                "label": "Due Date",
                "type": "date",
                "format": "DD MMM YYYY",
                "highlight_if_overdue": true
              },
              {
                "field": "customer_id",
                "label": "Customer",
                "type": "reference",
                "reference_entity": "customer",
                "display_field": "name",
                "link": true
              },
              {
                "field": "amount",
                "label": "Total Amount",
                "type": "currency",
                "format": "INR",
                "large": true
              },
              {
                "field": "amount_paid",
                "label": "Amount Paid",
                "type": "currency",
                "format": "INR"
              },
              {
                "field": "amount_outstanding",
                "label": "Outstanding",
                "type": "computed",
                "compute": "amount - amount_paid",
                "display_type": "currency",
                "format": "INR",
                "highlight": "warning"
              },
              {
                "field": "status",
                "label": "Status",
                "type": "status_badge",
                "status_colors": {
                  "open": "blue",
                  "overdue": "red",
                  "paid": "green"
                }
              }
            ]
          },
          {
            "id": "sap_info",
            "title": "SAP Details",
            "collapsible": true,
            "layout": "two_column",
            "fields": [
              {
                "field": "sap_document_number",
                "label": "SAP Doc #",
                "type": "text"
              },
              {
                "field": "sap_sync_status",
                "label": "Sync Status",
                "type": "status_badge"
              },
              {
                "field": "sap_last_sync",
                "label": "Last Synced",
                "type": "datetime",
                "format": "relative"
              }
            ]
          }
        ]
      },
      {
        "id": "line_items",
        "label": "Line Items",
        "icon": "📝",
        "type": "child_entity",
        "child_entity": "invoice_line_item",
        "parent_field": "invoice_id",
        "display_mode": "table",
        "columns": [
          {"field": "description", "label": "Description"},
          {"field": "quantity", "label": "Qty", "type": "number"},
          {"field": "unit_price", "label": "Unit Price", "type": "currency"},
          {"field": "total", "label": "Total", "type": "currency"}
        ],
        "show_total": true,
        "total_field": "total"
      },
      {
        "id": "payments",
        "label": "Payments",
        "icon": "💰",
        "type": "child_entity",
        "child_entity": "payment",
        "parent_field": "invoice_id",
        "display_mode": "timeline",
        "timeline_config": {
          "date_field": "payment_date",
          "title_field": "payment_method",
          "amount_field": "amount",
          "description_field": "notes"
        }
      },
      {
        "id": "communications",
        "label": "Communications",
        "icon": "💬",
        "type": "audit_log",
        "filter": {
          "entity_name": "invoice",
          "entity_id": "{id}",
          "action_types": ["reminder_sent", "escalation_sent", "email_sent"]
        },
        "display_mode": "timeline"
      },
      {
        "id": "history",
        "label": "History",
        "icon": "🕐",
        "type": "audit_log",
        "filter": {
          "entity_name": "invoice",
          "entity_id": "{id}"
        },
        "display_mode": "timeline",
        "show_changes": true
      }
    ]
  }
}
```

---

## 3. React List View Component

```tsx
// components/EntityListView.tsx
import React, { useState, useEffect } from 'react';
import { EntityUISchema, ListViewConfig } from './types';
import { apiFetch } from '../api';
import { ColumnHeader } from './ColumnHeader';
import { TableCell } from './TableCell';
import { FilterBar } from './FilterBar';

interface EntityListViewProps {
  entityName: string;
  uiSchema: EntityUISchema;
  preFilters?: any;
}

export function EntityListView({ entityName, uiSchema, preFilters }: EntityListViewProps) {
  const [data, setData] = useState([]);
  const [filters, setFilters] = useState(preFilters || {});
  const [sort, setSort] = useState(uiSchema.list_view.default_sort);
  const [selectedRows, setSelectedRows] = useState<Set<string>>(new Set());

  useEffect(() => {
    fetchData();
  }, [filters, sort]);

  const fetchData = async () => {
    const response = await apiFetch(`/api/dynamic/${entityName}/list`, {
      method: 'POST',
      body: JSON.stringify({ filters, sort })
    });
    setData(response.data);
  };

  const handleRowAction = async (action: any, row: any) => {
    if (action.action === 'navigate') {
      const route = action.route.replace('{id}', row.id);
      navigate(route);
    }
    else if (action.action === 'workflow') {
      await triggerWorkflow(action.workflow_type, row.id);
      fetchData(); // Refresh
    }
    else if (action.action === 'update_status') {
      await updateStatus(row.id, action.new_status);
      fetchData();
    }
  };

  const handleBulkAction = async (action: any) => {
    if (action.action === 'bulk_workflow') {
      await bulkTriggerWorkflow(action.workflow_type, Array.from(selectedRows));
      setSelectedRows(new Set());
      fetchData();
    }
    else if (action.action === 'export') {
      await exportData(action.format, filters);
    }
  };

  const listView = uiSchema.list_view;

  return (
    <div className="entity-list-view">
      {/* Header */}
      <div className="list-header">
        <h1>
          <span className="icon">{uiSchema.icon}</span>
          {uiSchema.display_name_plural}
        </h1>
        <button className="btn-primary" onClick={() => openCreateModal()}>
          + New {uiSchema.display_name}
        </button>
      </div>

      {/* Filters */}
      <FilterBar
        filters={listView.filters}
        values={filters}
        onChange={setFilters}
      />

      {/* Bulk Actions */}
      {selectedRows.size > 0 && (
        <div className="bulk-actions">
          <span>{selectedRows.size} selected</span>
          {listView.bulk_actions.map(action => (
            <button
              key={action.id}
              onClick={() => handleBulkAction(action)}
            >
              {action.icon} {action.label}
            </button>
          ))}
        </div>
      )}

      {/* Table */}
      {data.length > 0 ? (
        <table className="entity-table">
          <thead>
            <tr>
              <th className="checkbox-col">
                <input
                  type="checkbox"
                  onChange={(e) => {
                    if (e.target.checked) {
                      setSelectedRows(new Set(data.map(row => row.id)));
                    } else {
                      setSelectedRows(new Set());
                    }
                  }}
                />
              </th>
              {listView.columns.map(col => (
                <ColumnHeader
                  key={col.field}
                  column={col}
                  sort={sort}
                  onSort={setSort}
                />
              ))}
              <th className="actions-col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {data.map(row => (
              <tr key={row.id}>
                <td>
                  <input
                    type="checkbox"
                    checked={selectedRows.has(row.id)}
                    onChange={(e) => {
                      const newSelected = new Set(selectedRows);
                      if (e.target.checked) {
                        newSelected.add(row.id);
                      } else {
                        newSelected.delete(row.id);
                      }
                      setSelectedRows(newSelected);
                    }}
                  />
                </td>
                {listView.columns.map(col => (
                  <TableCell
                    key={col.field}
                    column={col}
                    value={row[col.field]}
                    row={row}
                  />
                ))}
                <td className="actions">
                  {listView.row_actions
                    .filter(action => evaluateCondition(action.condition, row))
                    .map(action => (
                      <button
                        key={action.id}
                        className="btn-icon"
                        onClick={() => handleRowAction(action, row)}
                        title={action.label}
                      >
                        {action.icon}
                      </button>
                    ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <EmptyState config={listView.empty_state} />
      )}
    </div>
  );
}
```

---

## 4. React Detail View Component

```tsx
// components/EntityDetailView.tsx
import React, { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { EntityUISchema } from './types';
import { apiFetch } from '../api';
import { FieldRenderer } from './FieldRenderer';

interface EntityDetailViewProps {
  entityName: string;
  uiSchema: EntityUISchema;
}

export function EntityDetailView({ entityName, uiSchema }: EntityDetailViewProps) {
  const { id } = useParams();
  const [data, setData] = useState<any>(null);
  const [activeTab, setActiveTab] = useState(uiSchema.detail_view.tabs[0].id);

  useEffect(() => {
    fetchData();
  }, [id]);

  const fetchData = async () => {
    const response = await apiFetch(`/api/dynamic/${entityName}/${id}`);
    setData(response);
  };

  if (!data) return <div>Loading...</div>;

  const detailView = uiSchema.detail_view;
  const header = detailView.header;

  return (
    <div className="entity-detail-view">
      {/* Header */}
      <div className="detail-header">
        <div className="header-title">
          <h1>{data[header.title_field]}</h1>
          <div className="header-subtitle">
            {header.subtitle_fields.map(field => (
              <span key={field} className="subtitle-item">
                {data[field]}
              </span>
            ))}
          </div>
        </div>

        <div className="header-actions">
          {header.actions
            .filter(action => evaluateCondition(action.condition, data))
            .map(action => (
              <button
                key={action.id}
                className={`btn ${action.style || 'default'}`}
                onClick={() => handleAction(action, data)}
              >
                {action.icon} {action.label}
              </button>
            ))}
        </div>
      </div>

      {/* Tabs */}
      <div className="detail-tabs">
        <div className="tab-headers">
          {detailView.tabs.map(tab => (
            <button
              key={tab.id}
              className={`tab-header ${activeTab === tab.id ? 'active' : ''}`}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.icon} {tab.label}
            </button>
          ))}
        </div>

        <div className="tab-content">
          {detailView.tabs
            .filter(tab => tab.id === activeTab)
            .map(tab => (
              <TabContent
                key={tab.id}
                tab={tab}
                data={data}
                entityName={entityName}
              />
            ))}
        </div>
      </div>
    </div>
  );
}

function TabContent({ tab, data, entityName }: any) {
  if (tab.type === 'child_entity') {
    return (
      <ChildEntityView
        childEntityName={tab.child_entity}
        parentField={tab.parent_field}
        parentId={data.id}
        displayMode={tab.display_mode}
        config={tab}
      />
    );
  }

  if (tab.type === 'audit_log') {
    return (
      <AuditLogView
        filter={tab.filter}
        displayMode={tab.display_mode}
      />
    );
  }

  // Default: sections with fields
  return (
    <div className="tab-sections">
      {tab.sections.map((section: any) => (
        <div key={section.id} className="detail-section">
          <h3>{section.title}</h3>
          <div className={`field-grid ${section.layout}`}>
            {section.fields.map((field: any) => (
              <FieldRenderer
                key={field.field}
                field={field}
                value={data[field.field]}
                allData={data}
              />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
```

---

## 5. Backend API

```python
# api_gateway/routers/dynamic/entity_views.py
from fastapi import APIRouter, Depends
from core_platform.services.dynamic_entity_service import DynamicEntityService
from core_platform.services.entity_registry_service import EntityRegistryService

router = APIRouter(prefix="/api/dynamic", tags=["dynamic_entities"])

@router.post("/{entity_name}/list")
async def list_entities(
    entity_name: str,
    request: ListRequest,
    current_user: User = Depends(get_current_user),
    entity_service: DynamicEntityService = Depends(),
    registry_service: EntityRegistryService = Depends()
):
    """Get list of entities with filters, sorting, pagination"""

    # Get UI schema
    registry = await registry_service.get_by_entity_name(entity_name)
    ui_schema = registry.ui_schema

    # Apply RLS automatically
    entities = await entity_service.list(
        entity_name=entity_name,
        filters=request.filters,
        sort=request.sort,
        page=request.page,
        page_size=request.page_size,
        user=current_user  # ← Applies RLS
    )

    # Compute calculated fields
    for entity in entities:
        for col in ui_schema['list_view']['columns']:
            if col.get('type') == 'computed':
                entity[col['field']] = await _compute_field(
                    col['compute'],
                    entity
                )

    return {
        "data": entities,
        "total": await entity_service.count(entity_name, request.filters, current_user),
        "page": request.page,
        "page_size": request.page_size
    }


@router.get("/{entity_name}/{entity_id}")
async def get_entity_detail(
    entity_name: str,
    entity_id: str,
    current_user: User = Depends(get_current_user),
    entity_service: DynamicEntityService = Depends()
):
    """Get entity detail with all related data"""

    # Get main entity (RLS applied)
    entity = await entity_service.get(
        entity_name=entity_name,
        entity_id=entity_id,
        user=current_user
    )

    if not entity:
        raise HTTPException(404, "Entity not found")

    return entity
```

---

## 6. AI Generation of UI Schemas

```python
# Prompt for AI to generate UI schema
ui_generation_prompt = f"""
Generate a complete UI schema for this entity:

Entity: {entity_name}
Fields: {entity_fields}
Business Context: {business_description}

Create:
1. List view with meaningful columns (not all fields - select 5-7 most important)
2. Computed columns (e.g., days_overdue, total_outstanding)
3. Status badges with colors
4. Useful filters (status, date ranges, amounts)
5. Row actions based on entity status
6. Bulk actions
7. Detail view with tabs:
   - Overview (key fields in sections)
   - Related entities (child tables)
   - Activity/communications timeline
   - Audit history

Use business-friendly labels, not database field names.
Add conditional formatting (highlight overdue items, high values, etc.)

Output JSON matching this schema:
{ui_schema_template}
"""
```

---

## 7. Benefits

✅ **Native Look & Feel**: Each entity has custom, domain-specific UI

✅ **Smart Tables**: Computed columns, conditional colors, status badges

✅ **Contextual Actions**: Actions appear based on entity state

✅ **Rich Detail Views**: Tabs, sections, related entities, timelines

✅ **No Code**: Entirely JSON-driven

✅ **AI-Generated**: Automatically created with playbook

---

## 8. Next Steps

This is part 2 of the Dynamic UI Generation system:

1. ✅ **Dynamic Navigation System** (docs/architecture/playbook/dynamic_navigation_system.md)
2. ✅ **Entity List & Detail Views** (this document)
3. 📄 **Form Generation** (next)
4. 📄 **Workflow UI Widgets** (pending)
5. 📄 **Dashboard Generation** (pending)

---

**File**: `docs/architecture/playbook/entity_list_detail_views.md`
**Author**: AI Playbook Platform Team
**Date**: 2025-01-21
**Status**: Design v1.0
