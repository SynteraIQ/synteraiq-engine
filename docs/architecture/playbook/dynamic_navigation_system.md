# Dynamic Navigation & Menu System

**Problem**: AI-generated playbooks need navigation and menus that feel native and purpose-built (like CapEx), not generic CRUD interfaces.

**Solution**: Configuration-driven navigation system with intelligent rendering engine.

---

## 1. Design Principles

### What to Avoid ❌
- Generic "Tables" or "Entities" menu
- Database field names exposed to users
- Same layout for every playbook
- Technical terminology in navigation

### What to Achieve ✅
- Domain-specific menu labels ("Invoices", "Customers", "Payments")
- Business-oriented grouping (not by entity type)
- Custom icons and badges
- Contextual actions per menu item
- Feels hand-crafted for each domain

---

## 2. Navigation Schema Structure

```json
{
  "playbook_id": "receivables-automation",
  "display_name": "Receivables Management",
  "icon": "💰",

  "sections": [
    {
      "id": "dashboard",
      "label": "Dashboard",
      "icon": "🏠",
      "type": "dashboard",
      "route": "/receivables/dashboard",
      "order": 1
    },
    {
      "id": "invoices_section",
      "label": "Invoices",
      "icon": "📄",
      "type": "entity_group",
      "order": 2,
      "items": [
        {
          "id": "all_invoices",
          "label": "All Invoices",
          "route": "/receivables/invoices",
          "entity_name": "invoice",
          "view": "list",
          "badge": {
            "type": "count",
            "source": "entity",
            "filter": null
          }
        },
        {
          "id": "overdue_invoices",
          "label": "Overdue",
          "route": "/receivables/invoices/overdue",
          "entity_name": "invoice",
          "view": "list",
          "filter": {"field": "status", "operator": "equals", "value": "overdue"},
          "badge": {
            "type": "count",
            "source": "entity",
            "filter": {"field": "status", "operator": "equals", "value": "overdue"},
            "color": "red"
          }
        },
        {
          "id": "high_value_invoices",
          "label": "High Value (>10L)",
          "route": "/receivables/invoices/high-value",
          "entity_name": "invoice",
          "view": "list",
          "filter": {"field": "amount", "operator": "greater_than", "value": 1000000}
        }
      ]
    },
    {
      "id": "customers_section",
      "label": "Customers",
      "icon": "👥",
      "type": "entity_group",
      "order": 3,
      "items": [
        {
          "id": "all_customers",
          "label": "All Customers",
          "route": "/receivables/customers",
          "entity_name": "customer",
          "view": "list"
        },
        {
          "id": "vip_customers",
          "label": "VIP Customers",
          "route": "/receivables/customers/vip",
          "entity_name": "customer",
          "view": "list",
          "filter": {"field": "customer_tier", "operator": "equals", "value": "VIP"}
        }
      ]
    },
    {
      "id": "workflows_section",
      "label": "Workflows",
      "icon": "🔄",
      "type": "workflow_group",
      "order": 4,
      "items": [
        {
          "id": "active_followups",
          "label": "Active Follow-ups",
          "route": "/receivables/workflows/followups",
          "workflow_type": "followup_workflow",
          "status_filter": "running"
        },
        {
          "id": "escalations",
          "label": "Escalations",
          "route": "/receivables/workflows/escalations",
          "workflow_type": "escalation_workflow",
          "badge": {
            "type": "count",
            "source": "workflow",
            "status": "pending_approval",
            "color": "orange"
          }
        }
      ]
    },
    {
      "id": "reports_section",
      "label": "Reports",
      "icon": "📊",
      "type": "report_group",
      "order": 5,
      "items": [
        {
          "id": "aging_report",
          "label": "Aging Report",
          "route": "/receivables/reports/aging",
          "report_type": "aging_analysis"
        },
        {
          "id": "collection_efficiency",
          "label": "Collection Efficiency",
          "route": "/receivables/reports/efficiency",
          "report_type": "efficiency_metrics"
        }
      ]
    },
    {
      "id": "settings_section",
      "label": "Settings",
      "icon": "⚙️",
      "type": "settings",
      "route": "/receivables/settings",
      "order": 6,
      "requires_permission": "receivables:settings:manage"
    }
  ],

  "quick_actions": [
    {
      "id": "create_invoice",
      "label": "New Invoice",
      "icon": "➕",
      "action": "modal",
      "entity_name": "invoice",
      "form_type": "create"
    },
    {
      "id": "manual_followup",
      "label": "Manual Follow-up",
      "icon": "📧",
      "action": "modal",
      "workflow_type": "manual_followup"
    }
  ]
}
```

---

## 3. Storage in Entity Registry

Navigation config is stored alongside the playbook:

```python
class EntityRegistry(BaseEntity):
    __tablename__ = "entity_registry"

    playbook_id = Column(UUID, ForeignKey('workflow_templates.id'))

    # UI Configurations
    navigation_schema = Column(JSON, nullable=False)  # ← Navigation config
    ui_schema = Column(JSON, nullable=False)          # Entity forms/views
    theme_config = Column(JSON, nullable=True)        # Colors, branding
```

---

## 4. React Navigation Component

```tsx
// components/DynamicNavigation.tsx
import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { PlaybookNavigationConfig, NavSection } from './types';
import { useBadgeCount } from './hooks/useBadgeCount';

interface DynamicNavigationProps {
  config: PlaybookNavigationConfig;
  playbookId: string;
}

export function DynamicNavigation({ config, playbookId }: DynamicNavigationProps) {
  const location = useLocation();

  return (
    <nav className="playbook-sidebar">
      {/* Playbook Header */}
      <div className="playbook-header">
        <span className="playbook-icon">{config.icon}</span>
        <h2 className="playbook-title">{config.display_name}</h2>
      </div>

      {/* Quick Actions */}
      {config.quick_actions && (
        <div className="quick-actions">
          {config.quick_actions.map(action => (
            <QuickActionButton key={action.id} action={action} />
          ))}
        </div>
      )}

      {/* Navigation Sections */}
      <div className="nav-sections">
        {config.sections
          .sort((a, b) => a.order - b.order)
          .map(section => (
            <NavigationSection
              key={section.id}
              section={section}
              currentPath={location.pathname}
            />
          ))}
      </div>
    </nav>
  );
}

function NavigationSection({ section, currentPath }: {
  section: NavSection;
  currentPath: string;
}) {
  const isActive = currentPath.startsWith(section.route || '');

  // Simple section (dashboard, settings)
  if (section.type === 'dashboard' || section.type === 'settings') {
    return (
      <Link
        to={section.route}
        className={`nav-item ${isActive ? 'active' : ''}`}
      >
        <span className="nav-icon">{section.icon}</span>
        <span className="nav-label">{section.label}</span>
      </Link>
    );
  }

  // Group section (has sub-items)
  return (
    <div className="nav-group">
      <div className="nav-group-header">
        <span className="nav-icon">{section.icon}</span>
        <span className="nav-label">{section.label}</span>
      </div>

      <div className="nav-group-items">
        {section.items?.map(item => (
          <NavItem
            key={item.id}
            item={item}
            isActive={currentPath === item.route}
          />
        ))}
      </div>
    </div>
  );
}

function NavItem({ item, isActive }: { item: any; isActive: boolean }) {
  const badgeCount = useBadgeCount(item.badge);

  return (
    <Link
      to={item.route}
      className={`nav-sub-item ${isActive ? 'active' : ''}`}
    >
      <span className="nav-label">{item.label}</span>

      {badgeCount !== null && badgeCount > 0 && (
        <span className={`badge badge-${item.badge?.color || 'primary'}`}>
          {badgeCount}
        </span>
      )}
    </Link>
  );
}
```

---

## 5. Badge Count Hook

```tsx
// hooks/useBadgeCount.tsx
import { useEffect, useState } from 'react';
import { apiFetch } from '../api';

export function useBadgeCount(badgeConfig: BadgeConfig | undefined): number | null {
  const [count, setCount] = useState<number | null>(null);

  useEffect(() => {
    if (!badgeConfig) return;

    const fetchCount = async () => {
      if (badgeConfig.source === 'entity') {
        // Query entity with filter
        const response = await apiFetch(
          `/api/dynamic/${badgeConfig.entity_name}/count`,
          {
            method: 'POST',
            body: JSON.stringify({ filter: badgeConfig.filter })
          }
        );
        setCount(response.count);
      }
      else if (badgeConfig.source === 'workflow') {
        // Query workflow instances
        const response = await apiFetch(
          `/api/workflows/instances/count`,
          {
            method: 'POST',
            body: JSON.stringify({
              workflow_type: badgeConfig.workflow_type,
              status: badgeConfig.status
            })
          }
        );
        setCount(response.count);
      }
    };

    fetchCount();

    // Refresh every 30 seconds
    const interval = setInterval(fetchCount, 30000);
    return () => clearInterval(interval);

  }, [badgeConfig]);

  return count;
}
```

---

## 6. Backend API Endpoints

### 6.1 Get Navigation Config

```python
# api_gateway/routers/playbook/navigation.py
from fastapi import APIRouter, Depends
from core_platform.services.entity_registry_service import EntityRegistryService

router = APIRouter(prefix="/api/playbooks", tags=["playbooks"])

@router.get("/{playbook_id}/navigation")
async def get_navigation_config(
    playbook_id: str,
    current_user: User = Depends(get_current_user),
    entity_service: EntityRegistryService = Depends()
):
    """Get navigation configuration for a playbook"""

    # Get from entity registry
    registry = await entity_service.get_by_playbook_id(playbook_id)

    if not registry:
        raise HTTPException(404, "Playbook not found")

    # Check permissions - user needs access to at least one menu item
    navigation_config = registry.navigation_schema

    # Filter menu items based on user permissions
    filtered_config = await _filter_by_permissions(
        navigation_config,
        current_user
    )

    return filtered_config


async def _filter_by_permissions(
    config: dict,
    user: User
) -> dict:
    """Remove menu items user doesn't have permission to see"""

    filtered_sections = []

    for section in config['sections']:
        # Check section-level permission
        if section.get('requires_permission'):
            if not user.has_permission(section['requires_permission']):
                continue

        # Filter sub-items
        if section.get('items'):
            filtered_items = []
            for item in section['items']:
                # Check entity permissions
                if item.get('entity_name'):
                    if user.has_permission(f"{item['entity_name']}:view"):
                        filtered_items.append(item)
                else:
                    filtered_items.append(item)

            section['items'] = filtered_items

        filtered_sections.append(section)

    config['sections'] = filtered_sections
    return config
```

### 6.2 Badge Count Endpoint

```python
@router.post("/api/dynamic/{entity_name}/count")
async def get_entity_count(
    entity_name: str,
    filter_request: dict,
    current_user: User = Depends(get_current_user),
    entity_service: DynamicEntityService = Depends()
):
    """Get count of entities matching filter (for badges)"""

    # Apply RLS - user sees only their workspace data
    count = await entity_service.count(
        entity_name=entity_name,
        filter=filter_request.get('filter'),
        user=current_user
    )

    return {"count": count}
```

---

## 7. AI Generation of Navigation Config

When AI generates a playbook, it creates navigation structure:

```python
# Prompt for AI
navigation_prompt = f"""
Generate a navigation menu configuration for this playbook:

Playbook: {playbook_name}
Domain: {domain}
Entities: {entity_names}
Workflows: {workflow_types}

Create a navigation structure with:
1. Dashboard section (always first)
2. Entity sections grouped by business function (not by entity type)
3. Workflow section for active workflows
4. Reports section
5. Settings section (if needed)

For each entity section, create useful filtered views:
- "All {Entity}"
- Common filters (overdue, high-value, pending, etc.)
- VIP/priority items

Add badges to show counts for actionable items (pending approvals, overdue items).

Use business-friendly labels, not technical entity names.

Output JSON matching this schema:
{navigation_schema_template}
"""
```

**Example AI Output**:

For "Receivables Management" playbook, AI generates:
- Dashboard
- Invoices (All, Overdue, High Value)
- Customers (All, VIP, At Risk)
- Follow-up Workflows (Active, Escalations)
- Reports (Aging, Collection Efficiency)
- Settings

---

## 8. Benefits

✅ **Feels Native**: Each playbook has custom navigation tailored to domain

✅ **Dynamic Badges**: Real-time counts of actionable items

✅ **Permission-Aware**: Users see only what they can access

✅ **No Code Required**: Entirely configuration-driven

✅ **AI-Generated**: Automatically created with playbook

✅ **Responsive**: Auto-updates when entities/workflows change

---

## 9. Next Documents

This is part of the Dynamic UI Generation system. Related documents:

1. ✅ **Dynamic Navigation System** (this document)
2. 📄 **Entity List & Detail Views** (next)
3. 📄 **Workflow UI Widgets** (pending)
4. 📄 **Dashboard Generation** (pending)
5. 📄 **Form Generation** (pending)

---

**File**: `docs/architecture/playbook/dynamic_navigation_system.md`
**Author**: AI Playbook Platform Team
**Date**: 2025-01-21
**Status**: Design v1.0
