# Dynamic Form Generation

**Problem**: Need to create/edit dynamic entities without hand-coding forms for each one.

**Solution**: Schema-driven form generation with validation, conditional fields, and rich widgets.

---

## 1. Form Schema Structure

Forms are defined in the entity's `ui_schema`:

```json
{
  "entity_name": "invoice",

  "forms": {
    "create": {
      "title": "Create New Invoice",
      "icon": "📄",
      "submit_label": "Create Invoice",
      "cancel_label": "Cancel",

      "layout": "single_page",

      "sections": [
        {
          "id": "customer_info",
          "title": "Customer Information",
          "collapsible": false,
          "fields": [
            {
              "field": "customer_id",
              "label": "Customer",
              "type": "autocomplete",
              "required": true,
              "source": {
                "entity": "customer",
                "search_fields": ["name", "customer_code"],
                "display_format": "{name} ({customer_code})"
              },
              "validation": {
                "required": "Customer is required"
              },
              "help_text": "Select the customer for this invoice"
            }
          ]
        },
        {
          "id": "invoice_details",
          "title": "Invoice Details",
          "fields": [
            {
              "field": "invoice_number",
              "label": "Invoice Number",
              "type": "text",
              "required": true,
              "auto_generate": {
                "enabled": true,
                "pattern": "INV-{year}-{sequence:4}",
                "editable": false
              },
              "validation": {
                "required": "Invoice number is required",
                "pattern": "^INV-\\d{4}-\\d{4}$",
                "unique": true
              }
            },
            {
              "field": "invoice_date",
              "label": "Invoice Date",
              "type": "date",
              "required": true,
              "default": "today",
              "validation": {
                "required": "Invoice date is required",
                "max_date": "today"
              }
            },
            {
              "field": "due_date",
              "label": "Due Date",
              "type": "date",
              "required": true,
              "default": "today+30",
              "validation": {
                "required": "Due date is required",
                "min_date": "{invoice_date}",
                "custom": "due_date >= invoice_date"
              }
            },
            {
              "field": "payment_terms",
              "label": "Payment Terms",
              "type": "select",
              "required": true,
              "options": [
                {"value": "net_15", "label": "Net 15 Days"},
                {"value": "net_30", "label": "Net 30 Days"},
                {"value": "net_60", "label": "Net 60 Days"},
                {"value": "immediate", "label": "Immediate"}
              ],
              "default": "net_30",
              "on_change": {
                "action": "update_field",
                "target": "due_date",
                "compute": "invoice_date + payment_terms_days"
              }
            }
          ]
        },
        {
          "id": "line_items",
          "title": "Line Items",
          "type": "repeater",
          "min_rows": 1,
          "max_rows": 50,
          "fields": [
            {
              "field": "description",
              "label": "Description",
              "type": "text",
              "required": true,
              "width": "40%"
            },
            {
              "field": "quantity",
              "label": "Quantity",
              "type": "number",
              "required": true,
              "min": 1,
              "default": 1,
              "width": "15%",
              "on_change": {
                "action": "compute",
                "target": "total",
                "formula": "quantity * unit_price"
              }
            },
            {
              "field": "unit_price",
              "label": "Unit Price",
              "type": "currency",
              "required": true,
              "min": 0,
              "format": "INR",
              "width": "20%",
              "on_change": {
                "action": "compute",
                "target": "total",
                "formula": "quantity * unit_price"
              }
            },
            {
              "field": "total",
              "label": "Total",
              "type": "currency",
              "computed": true,
              "formula": "quantity * unit_price",
              "format": "INR",
              "readonly": true,
              "width": "20%"
            }
          ],
          "summary": {
            "field": "total",
            "label": "Subtotal",
            "type": "sum"
          }
        },
        {
          "id": "totals",
          "title": "Totals",
          "fields": [
            {
              "field": "subtotal",
              "label": "Subtotal",
              "type": "currency",
              "computed": true,
              "formula": "sum(line_items.total)",
              "readonly": true,
              "format": "INR"
            },
            {
              "field": "tax_rate",
              "label": "Tax Rate (%)",
              "type": "number",
              "default": 18,
              "min": 0,
              "max": 100,
              "step": 0.01,
              "on_change": {
                "action": "compute",
                "target": "tax_amount",
                "formula": "subtotal * (tax_rate / 100)"
              }
            },
            {
              "field": "tax_amount",
              "label": "Tax Amount",
              "type": "currency",
              "computed": true,
              "formula": "subtotal * (tax_rate / 100)",
              "readonly": true,
              "format": "INR"
            },
            {
              "field": "total_amount",
              "label": "Total Amount",
              "type": "currency",
              "computed": true,
              "formula": "subtotal + tax_amount",
              "readonly": true,
              "format": "INR",
              "highlight": true,
              "large": true
            }
          ]
        },
        {
          "id": "additional_info",
          "title": "Additional Information",
          "collapsible": true,
          "collapsed": true,
          "fields": [
            {
              "field": "notes",
              "label": "Notes",
              "type": "textarea",
              "rows": 3,
              "placeholder": "Add any additional notes..."
            },
            {
              "field": "reference_number",
              "label": "Reference Number",
              "type": "text",
              "help_text": "PO number or other reference"
            }
          ]
        }
      ],

      "on_submit": {
        "action": "create_entity",
        "entity": "invoice",
        "then": [
          {
            "action": "show_notification",
            "type": "success",
            "message": "Invoice {invoice_number} created successfully"
          },
          {
            "action": "navigate",
            "route": "/receivables/invoices/{id}"
          }
        ]
      }
    },

    "edit": {
      "title": "Edit Invoice",
      "icon": "✏️",
      "submit_label": "Save Changes",
      "cancel_label": "Cancel",

      "inherit_from": "create",
      "overrides": {
        "sections": {
          "invoice_details": {
            "fields": {
              "invoice_number": {
                "readonly": true,
                "help_text": "Invoice number cannot be changed"
              }
            }
          }
        }
      },

      "on_submit": {
        "action": "update_entity",
        "entity": "invoice",
        "then": [
          {
            "action": "show_notification",
            "type": "success",
            "message": "Invoice updated successfully"
          },
          {
            "action": "reload"
          }
        ]
      }
    },

    "quick_create": {
      "title": "Quick Invoice",
      "description": "Create invoice with minimal details",
      "icon": "⚡",
      "submit_label": "Create",

      "layout": "compact",

      "fields": [
        {
          "field": "customer_id",
          "label": "Customer",
          "type": "autocomplete",
          "required": true,
          "source": {"entity": "customer"}
        },
        {
          "field": "amount",
          "label": "Amount",
          "type": "currency",
          "required": true,
          "format": "INR"
        },
        {
          "field": "due_date",
          "label": "Due Date",
          "type": "date",
          "required": true,
          "default": "today+30"
        }
      ],

      "on_submit": {
        "action": "create_entity",
        "entity": "invoice",
        "defaults": {
          "invoice_number": "auto",
          "invoice_date": "today",
          "status": "open"
        },
        "then": [
          {
            "action": "show_notification",
            "type": "success",
            "message": "Invoice created"
          },
          {
            "action": "close_modal"
          },
          {
            "action": "refresh_list"
          }
        ]
      }
    }
  }
}
```

---

## 2. Field Types

### Text Fields
```json
{
  "field": "name",
  "label": "Customer Name",
  "type": "text",
  "placeholder": "Enter customer name",
  "validation": {
    "required": "Name is required",
    "min_length": 3,
    "max_length": 100,
    "pattern": "^[a-zA-Z ]+$"
  }
}
```

### Number Fields
```json
{
  "field": "quantity",
  "label": "Quantity",
  "type": "number",
  "min": 1,
  "max": 1000,
  "step": 1,
  "default": 1
}
```

### Currency Fields
```json
{
  "field": "amount",
  "label": "Amount",
  "type": "currency",
  "format": "INR",
  "min": 0,
  "validation": {
    "required": "Amount is required",
    "min": 0,
    "max": 100000000
  }
}
```

### Date/DateTime Fields
```json
{
  "field": "due_date",
  "label": "Due Date",
  "type": "date",
  "default": "today+30",
  "min_date": "today",
  "max_date": "today+365"
}
```

### Select/Dropdown
```json
{
  "field": "status",
  "label": "Status",
  "type": "select",
  "options": [
    {"value": "draft", "label": "Draft"},
    {"value": "open", "label": "Open"},
    {"value": "paid", "label": "Paid"}
  ],
  "default": "draft"
}
```

### Autocomplete (Entity Reference)
```json
{
  "field": "customer_id",
  "label": "Customer",
  "type": "autocomplete",
  "source": {
    "entity": "customer",
    "search_fields": ["name", "email", "customer_code"],
    "display_format": "{name} - {customer_code}",
    "min_chars": 2
  },
  "allow_create": true,
  "create_form": "customer_quick_create"
}
```

### File Upload
```json
{
  "field": "attachments",
  "label": "Attachments",
  "type": "file_upload",
  "multiple": true,
  "max_files": 5,
  "max_size_mb": 10,
  "allowed_types": ["pdf", "jpg", "png", "xlsx"],
  "storage": "s3"
}
```

### Rich Text
```json
{
  "field": "description",
  "label": "Description",
  "type": "rich_text",
  "toolbar": ["bold", "italic", "bullet_list", "link"],
  "max_length": 5000
}
```

### Checkbox/Boolean
```json
{
  "field": "is_vip",
  "label": "VIP Customer",
  "type": "checkbox",
  "default": false,
  "help_text": "Check if this is a VIP customer"
}
```

### Radio Group
```json
{
  "field": "priority",
  "label": "Priority",
  "type": "radio",
  "options": [
    {"value": "low", "label": "Low", "description": "Standard processing"},
    {"value": "medium", "label": "Medium", "description": "Process within 3 days"},
    {"value": "high", "label": "High", "description": "Process immediately"}
  ],
  "default": "medium"
}
```

---

## 3. React Form Component

```tsx
// components/DynamicForm.tsx
import React, { useState, useEffect } from 'react';
import { FormSchema, FieldConfig } from './types';
import { FieldRenderer } from './FieldRenderer';
import { validateForm } from './validation';
import { apiFetch } from '../api';

interface DynamicFormProps {
  entityName: string;
  formType: 'create' | 'edit' | 'quick_create';
  formSchema: FormSchema;
  initialData?: any;
  onSuccess?: (data: any) => void;
  onCancel?: () => void;
}

export function DynamicForm({
  entityName,
  formType,
  formSchema,
  initialData = {},
  onSuccess,
  onCancel
}: DynamicFormProps) {
  const [formData, setFormData] = useState(initialData);
  const [errors, setErrors] = useState({});
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Initialize with defaults
  useEffect(() => {
    const dataWithDefaults = { ...formData };

    formSchema.sections?.forEach(section => {
      section.fields?.forEach(field => {
        if (field.default && !dataWithDefaults[field.field]) {
          dataWithDefaults[field.field] = resolveDefault(field.default);
        }
      });
    });

    setFormData(dataWithDefaults);
  }, []);

  const handleFieldChange = (fieldName: string, value: any, fieldConfig: FieldConfig) => {
    const newData = { ...formData, [fieldName]: value };

    // Handle on_change actions
    if (fieldConfig.on_change) {
      if (fieldConfig.on_change.action === 'compute') {
        const targetField = fieldConfig.on_change.target;
        const formula = fieldConfig.on_change.formula;
        newData[targetField] = evaluateFormula(formula, newData);
      }
    }

    setFormData(newData);

    // Clear error for this field
    const newErrors = { ...errors };
    delete newErrors[fieldName];
    setErrors(newErrors);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    // Validate
    const validationErrors = validateForm(formData, formSchema);
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    setIsSubmitting(true);

    try {
      let response;

      if (formType === 'create' || formType === 'quick_create') {
        // Create entity
        const dataToSubmit = { ...formData };

        // Merge defaults from on_submit
        if (formSchema.on_submit?.defaults) {
          Object.assign(dataToSubmit, formSchema.on_submit.defaults);
        }

        response = await apiFetch(`/api/dynamic/${entityName}`, {
          method: 'POST',
          body: JSON.stringify(dataToSubmit)
        });
      } else {
        // Update entity
        response = await apiFetch(`/api/dynamic/${entityName}/${formData.id}`, {
          method: 'PUT',
          body: JSON.stringify(formData)
        });
      }

      // Execute on_submit actions
      await executeActions(formSchema.on_submit?.then || [], response);

      if (onSuccess) {
        onSuccess(response);
      }
    } catch (error) {
      setErrors({ _form: error.message });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="dynamic-form">
      <div className="form-header">
        <h2>
          {formSchema.icon && <span className="icon">{formSchema.icon}</span>}
          {formSchema.title}
        </h2>
        {formSchema.description && (
          <p className="form-description">{formSchema.description}</p>
        )}
      </div>

      {errors._form && (
        <div className="form-error">{errors._form}</div>
      )}

      <div className="form-sections">
        {formSchema.sections?.map(section => (
          <FormSection
            key={section.id}
            section={section}
            formData={formData}
            errors={errors}
            onChange={handleFieldChange}
          />
        ))}

        {/* Flat fields (for quick_create) */}
        {formSchema.fields?.map(field => (
          <FieldRenderer
            key={field.field}
            field={field}
            value={formData[field.field]}
            error={errors[field.field]}
            onChange={(value) => handleFieldChange(field.field, value, field)}
          />
        ))}
      </div>

      <div className="form-actions">
        {onCancel && (
          <button
            type="button"
            className="btn-secondary"
            onClick={onCancel}
            disabled={isSubmitting}
          >
            {formSchema.cancel_label || 'Cancel'}
          </button>
        )}
        <button
          type="submit"
          className="btn-primary"
          disabled={isSubmitting}
        >
          {isSubmitting ? 'Saving...' : (formSchema.submit_label || 'Submit')}
        </button>
      </div>
    </form>
  );
}

function FormSection({ section, formData, errors, onChange }: any) {
  const [isCollapsed, setIsCollapsed] = useState(section.collapsed || false);

  if (section.type === 'repeater') {
    return (
      <RepeaterSection
        section={section}
        formData={formData}
        errors={errors}
        onChange={onChange}
      />
    );
  }

  return (
    <div className="form-section">
      <div
        className="section-header"
        onClick={() => section.collapsible && setIsCollapsed(!isCollapsed)}
      >
        <h3>{section.title}</h3>
        {section.collapsible && (
          <span className="collapse-icon">
            {isCollapsed ? '▼' : '▲'}
          </span>
        )}
      </div>

      {!isCollapsed && (
        <div className={`section-fields ${section.layout || 'two_column'}`}>
          {section.fields.map((field: FieldConfig) => (
            <FieldRenderer
              key={field.field}
              field={field}
              value={formData[field.field]}
              error={errors[field.field]}
              onChange={(value) => onChange(field.field, value, field)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
```

---

## 4. Field Validation

```typescript
// validation.ts
export function validateForm(data: any, schema: FormSchema): Record<string, string> {
  const errors: Record<string, string> = {};

  const allFields = getAllFields(schema);

  for (const field of allFields) {
    const value = data[field.field];
    const validation = field.validation;

    if (!validation) continue;

    // Required
    if (validation.required && !value) {
      errors[field.field] = typeof validation.required === 'string'
        ? validation.required
        : `${field.label} is required`;
      continue;
    }

    if (!value) continue; // Skip other validations if empty and not required

    // String validations
    if (field.type === 'text' || field.type === 'textarea') {
      if (validation.min_length && value.length < validation.min_length) {
        errors[field.field] = `Minimum length is ${validation.min_length}`;
      }
      if (validation.max_length && value.length > validation.max_length) {
        errors[field.field] = `Maximum length is ${validation.max_length}`;
      }
      if (validation.pattern && !new RegExp(validation.pattern).test(value)) {
        errors[field.field] = validation.pattern_error || 'Invalid format';
      }
    }

    // Number validations
    if (field.type === 'number' || field.type === 'currency') {
      const numValue = typeof value === 'number' ? value : parseFloat(value);

      if (validation.min !== undefined && numValue < validation.min) {
        errors[field.field] = `Minimum value is ${validation.min}`;
      }
      if (validation.max !== undefined && numValue > validation.max) {
        errors[field.field] = `Maximum value is ${validation.max}`;
      }
    }

    // Date validations
    if (field.type === 'date' || field.type === 'datetime') {
      const dateValue = new Date(value);

      if (validation.min_date) {
        const minDate = resolveDate(validation.min_date, data);
        if (dateValue < minDate) {
          errors[field.field] = `Date must be on or after ${formatDate(minDate)}`;
        }
      }
      if (validation.max_date) {
        const maxDate = resolveDate(validation.max_date, data);
        if (dateValue > maxDate) {
          errors[field.field] = `Date must be on or before ${formatDate(maxDate)}`;
        }
      }
    }

    // Custom validation
    if (validation.custom) {
      const isValid = evaluateCondition(validation.custom, data);
      if (!isValid) {
        errors[field.field] = validation.custom_error || 'Invalid value';
      }
    }

    // Unique validation (async - handled separately)
    if (validation.unique) {
      // Will be checked on server
    }
  }

  return errors;
}
```

---

## 5. Backend Form Handler

```python
# api_gateway/routers/dynamic/entity_forms.py
from fastapi import APIRouter, Depends, HTTPException
from core_platform.services.dynamic_entity_service import DynamicEntityService
from core_platform.services.entity_registry_service import EntityRegistryService
from core_platform.services.validation_service import ValidationService

router = APIRouter(prefix="/api/dynamic", tags=["dynamic_forms"])

@router.post("/{entity_name}")
async def create_entity(
    entity_name: str,
    data: dict,
    current_user: User = Depends(get_current_user),
    entity_service: DynamicEntityService = Depends(),
    registry_service: EntityRegistryService = Depends(),
    validation_service: ValidationService = Depends()
):
    """Create new entity from form submission"""

    # Get entity schema
    registry = await registry_service.get_by_entity_name(entity_name)

    if not registry:
        raise HTTPException(404, "Entity not found")

    # Get form schema
    form_schema = registry.ui_schema.get('forms', {}).get('create')

    # Server-side validation
    validation_errors = await validation_service.validate(
        data,
        form_schema,
        registry.entity_schema
    )

    if validation_errors:
        raise HTTPException(400, {"errors": validation_errors})

    # Auto-generate fields
    for field in get_all_fields(form_schema):
        if field.get('auto_generate', {}).get('enabled'):
            data[field['field']] = await generate_field_value(
                field['auto_generate']['pattern'],
                entity_name
            )

    # Create entity (with RLS, audit trail, etc.)
    entity = await entity_service.create(
        entity_name=entity_name,
        data=data,
        user=current_user
    )

    return entity


@router.put("/{entity_name}/{entity_id}")
async def update_entity(
    entity_name: str,
    entity_id: str,
    data: dict,
    current_user: User = Depends(get_current_user),
    entity_service: DynamicEntityService = Depends(),
    validation_service: ValidationService = Depends()
):
    """Update entity from form submission"""

    # Similar to create, but use edit form schema
    # ... validation ...
    # ... update ...

    entity = await entity_service.update(
        entity_name=entity_name,
        entity_id=entity_id,
        data=data,
        user=current_user
    )

    return entity
```

---

## 6. AI Form Generation

```python
# Prompt for AI to generate forms
form_generation_prompt = f"""
Generate create and edit forms for this entity:

Entity: {entity_name}
Fields: {entity_fields}
Business Context: {business_description}

Create:
1. Full create form with sections:
   - Group related fields logically
   - Add validation rules
   - Set sensible defaults
   - Include help text
   - Make computed fields readonly
2. Edit form (inherit from create, mark some fields readonly)
3. Quick create form (minimal fields for fast entry)

Use appropriate field types:
- text, number, currency, date, datetime
- select, autocomplete (for references)
- textarea, rich_text
- checkbox, radio
- file_upload
- repeater (for child items)

Add validation:
- Required fields
- Min/max values
- Pattern matching
- Date constraints
- Custom business rules

Output JSON matching this schema:
{form_schema_template}
"""
```

---

## 7. Benefits

✅ **No Hand-Coding**: Forms generated from schema

✅ **Rich Validation**: Client + server-side validation

✅ **Smart Defaults**: Auto-generated fields, default values

✅ **Computed Fields**: Real-time calculations

✅ **Nested Data**: Repeater fields for line items

✅ **Conditional Logic**: Fields show/hide based on values

✅ **AI-Generated**: Created automatically with playbook

---

## 8. Complete UI Generation Suite

1. ✅ **Dynamic Navigation System** (docs/architecture/playbook/dynamic_navigation_system.md)
2. ✅ **Entity List & Detail Views** (docs/architecture/playbook/entity_list_detail_views.md)
3. ✅ **Form Generation** (this document)
4. 📄 **Workflow UI Widgets** (pending)
5. 📄 **Dashboard Generation** (pending)

Together, these provide a complete UI generation system for AI-generated playbooks.

---

**File**: `docs/architecture/playbook/form_generation.md`
**Author**: AI Playbook Platform Team
**Date**: 2025-01-21
**Status**: Design v1.0
