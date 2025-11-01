# Generic Search & Filter Metadata System - Design Document

## Executive Summary

This document outlines a generic, reusable system for exposing search and filter capabilities via metadata APIs. The system enables frontend applications to dynamically discover what fields are searchable and filterable for each resource type, eliminating hardcoded filter logic and enabling consistent UX across all list pages.

---

## Table of Contents

1. [Problem Statement](#problem-statement)
2. [Architecture Overview](#architecture-overview)
3. [API Contracts](#api-contracts)
4. [Backend Implementation Guide](#backend-implementation-guide)
5. [Frontend Integration Guide](#frontend-integration-guide)
6. [Examples](#examples)
7. [Benefits](#benefits)
8. [Migration Strategy](#migration-strategy)

---

## Problem Statement

### Current Issues

1. **Hardcoded Filters**: Frontend must know exactly what filters each endpoint supports
2. **Inconsistent UX**: Different pages have different filter capabilities
3. **Maintenance Burden**: Adding new filters requires frontend + backend changes
4. **Discovery Problem**: No way to know what fields are searchable vs filterable
5. **Documentation Drift**: API docs don't always reflect actual capabilities

### Desired State

- ✅ Frontend dynamically discovers available filters
- ✅ Consistent filter UI across all list pages
- ✅ Self-documenting APIs
- ✅ Easy to add new filters (backend-only change)
- ✅ Type-safe filter inputs

---

## Architecture Overview

### High-Level Flow

```
┌─────────────┐         GET /metadata         ┌─────────────┐
│             │ ──────────────────────────────>│             │
│  Frontend   │                                 │   Backend   │
│             │<──────────────────────────────│             │
└─────────────┘    Metadata Response           └─────────────┘
      │                                               │
      │ 1. Fetch metadata on page load               │
      │ 2. Build filter UI dynamically               │
      │ 3. Apply filters in search requests          │
      │                                               │
      v                                               v
┌─────────────────────────────────────────────────────────┐
│  Metadata Response Example:                             │
│  {                                                       │
│    "searchable_fields": ["name", "email", "code"],     │
│    "filters": [                                         │
│      {                                                   │
│        "key": "status",                                 │
│        "type": "enum",                                  │
│        "label": "Status",                               │
│        "options": [                                      │
│          {"value": "active", "label": "Active"},       │
│          {"value": "inactive", "label": "Inactive"}    │
│        ]                                                 │
│      }                                                   │
│    ]                                                     │
│  }                                                       │
└─────────────────────────────────────────────────────────┘
```

### Key Components

1. **Metadata API**: Returns search and filter capabilities for a resource
2. **Filter Descriptor**: Standardized format for describing filters
3. **Search Descriptor**: Defines which fields support text search
4. **Frontend Filter Builder**: Dynamically generates filter UI
5. **Backend Filter Engine**: Applies filters to database queries

---

## API Contracts

### 1. Metadata Endpoint

**Pattern**: `GET /api/v1/{resource}/metadata`

**Response Schema**:

```typescript
interface MetadataResponse {
  success: boolean;
  data: ResourceMetadata;
  message: string;
}

interface ResourceMetadata {
  // Search configuration
  search: SearchMetadata;
  
  // Filter configuration
  filters: FilterDescriptor[];
  
  // Sort configuration
  sortable_fields: SortableField[];
  
  // Default settings
  defaults: {
    page_size: number;
    sort_by?: string;
    sort_order?: "asc" | "desc";
  };
  
  // Resource information
  resource: {
    name: string;
    display_name: string;
    description?: string;
  };
}

interface SearchMetadata {
  // Fields that support text search
  fields: string[];
  
  // Display labels for search fields
  field_labels: Record<string, string>;
  
  // Search behavior
  behavior: {
    case_sensitive: boolean;
    partial_match: boolean;
    min_length?: number;
  };
  
  // Example searches
  examples?: string[];
}

interface FilterDescriptor {
  // Unique key for the filter (maps to query param)
  key: string;
  
  // Display label
  label: string;
  
  // Filter type
  type: FilterType;
  
  // Description (for tooltips)
  description?: string;
  
  // Whether filter is required
  required?: boolean;
  
  // Default value
  default_value?: any;
  
  // Type-specific configuration
  config: FilterConfig;
}

type FilterType = 
  | "enum"           // Single select from predefined options
  | "multi-enum"     // Multiple select from predefined options
  | "boolean"        // True/false toggle
  | "text"           // Text input
  | "number"         // Number input
  | "date"           // Single date picker
  | "date-range"     // Date range picker
  | "reference"      // Foreign key reference (autocomplete)
  | "custom";        // Custom filter logic

type FilterConfig = 
  | EnumFilterConfig
  | NumberFilterConfig
  | DateFilterConfig
  | ReferenceFilterConfig
  | CustomFilterConfig;

interface EnumFilterConfig {
  // Predefined options
  options: Array<{
    value: string | number;
    label: string;
    description?: string;
    icon?: string;
  }>;
  
  // Allow multiple selection
  multiple?: boolean;
  
  // Show "All" option
  show_all?: boolean;
}

interface NumberFilterConfig {
  // Min/max values
  min?: number;
  max?: number;
  
  // Step increment
  step?: number;
  
  // Support range queries
  range?: boolean;
  
  // Display format
  format?: "integer" | "decimal" | "currency" | "percentage";
  
  // Currency (if format is currency)
  currency?: string;
}

interface DateFilterConfig {
  // Min/max dates
  min_date?: string;  // ISO 8601
  max_date?: string;  // ISO 8601
  
  // Preset ranges
  presets?: Array<{
    label: string;
    value: string;  // e.g., "last_7_days", "this_month"
  }>;
  
  // Include time
  include_time?: boolean;
}

interface ReferenceFilterConfig {
  // Referenced resource
  resource: string;
  
  // API endpoint for fetching options
  endpoint: string;
  
  // Field to display in dropdown
  display_field: string;
  
  // Field to use as value
  value_field: string;
  
  // Enable search in dropdown
  searchable?: boolean;
}

interface CustomFilterConfig {
  // Component name (if frontend has custom component)
  component?: string;
  
  // Any custom configuration
  [key: string]: any;
}

interface SortableField {
  key: string;
  label: string;
  default_order?: "asc" | "desc";
}
```

---

### 2. Search Endpoint (Enhanced)

**Pattern**: `GET /api/v1/{resource}`

**Query Parameters**:

```typescript
interface SearchQueryParams {
  // Pagination
  page?: number;
  page_size?: number;
  
  // Text search
  search?: string;
  search_fields?: string[];  // Which fields to search (optional)
  
  // Sorting
  sort_by?: string;
  sort_order?: "asc" | "desc";
  
  // Dynamic filters (based on metadata)
  [filterKey: string]: any;
}
```

**Example**:
```
GET /api/v1/proposals?
  page=1&
  page_size=20&
  search=airport&
  search_fields=name,description&
  status=draft&
  priority=high&
  department_id=123&
  created_after=2025-01-01
```

**Response** (same pagination format we already have):

```typescript
interface SearchResponse<T> {
  success: boolean;
  data: T[];
  message: string;
  meta: {
    pagination: {
      page: number;
      page_size: number;
      total: number;
      total_pages: number;
      has_next: boolean;
      has_prev: boolean;
    };
    filters_applied: Record<string, any>;
    search_applied?: {
      term: string;
      fields: string[];
    };
  };
}
```

---

## Backend Implementation Guide

### Step 1: Create Metadata Service

**Location**: `core_platform/services/metadata/filter_metadata_service.py`

```python
"""
Filter Metadata Service

Provides metadata about search and filter capabilities for resources.
"""

from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from enum import Enum


class FilterType(str, Enum):
    ENUM = "enum"
    MULTI_ENUM = "multi-enum"
    BOOLEAN = "boolean"
    TEXT = "text"
    NUMBER = "number"
    DATE = "date"
    DATE_RANGE = "date-range"
    REFERENCE = "reference"
    CUSTOM = "custom"


@dataclass
class FilterDescriptor:
    """Describes a filter's metadata"""
    key: str
    label: str
    type: FilterType
    config: Dict[str, Any]
    description: Optional[str] = None
    required: bool = False
    default_value: Any = None


@dataclass
class SearchMetadata:
    """Describes search capabilities"""
    fields: List[str]
    field_labels: Dict[str, str]
    case_sensitive: bool = False
    partial_match: bool = True
    min_length: Optional[int] = None
    examples: Optional[List[str]] = None


@dataclass
class ResourceMetadata:
    """Complete metadata for a resource"""
    resource_name: str
    display_name: str
    search: SearchMetadata
    filters: List[FilterDescriptor]
    sortable_fields: List[Dict[str, Any]]
    defaults: Dict[str, Any]
    description: Optional[str] = None


class FilterMetadataService:
    """
    Service for building and managing filter metadata.
    
    Each resource can register its metadata using this service.
    """
    
    def __init__(self):
        self._registry: Dict[str, ResourceMetadata] = {}
    
    def register_resource(
        self,
        resource_name: str,
        metadata: ResourceMetadata
    ):
        """Register metadata for a resource"""
        self._registry[resource_name] = metadata
    
    def get_metadata(self, resource_name: str) -> Optional[ResourceMetadata]:
        """Get metadata for a resource"""
        return self._registry.get(resource_name)
    
    def to_api_response(self, metadata: ResourceMetadata) -> Dict[str, Any]:
        """Convert metadata to API response format"""
        return {
            "resource": {
                "name": metadata.resource_name,
                "display_name": metadata.display_name,
                "description": metadata.description
            },
            "search": {
                "fields": metadata.search.fields,
                "field_labels": metadata.search.field_labels,
                "behavior": {
                    "case_sensitive": metadata.search.case_sensitive,
                    "partial_match": metadata.search.partial_match,
                    "min_length": metadata.search.min_length
                },
                "examples": metadata.search.examples
            },
            "filters": [
                {
                    "key": f.key,
                    "label": f.label,
                    "type": f.type.value,
                    "description": f.description,
                    "required": f.required,
                    "default_value": f.default_value,
                    "config": f.config
                }
                for f in metadata.filters
            ],
            "sortable_fields": metadata.sortable_fields,
            "defaults": metadata.defaults
        }


# Global registry instance
filter_metadata_service = FilterMetadataService()
```

### Step 2: Define Resource Metadata

**Location**: `core_platform/metadata/capex_proposal_metadata.py`

```python
"""
Metadata for CapEx Proposals
"""

from core_platform.services.metadata.filter_metadata_service import (
    FilterDescriptor,
    FilterType,
    SearchMetadata,
    ResourceMetadata,
    filter_metadata_service
)


def get_proposal_metadata() -> ResourceMetadata:
    """Define metadata for proposal resource"""
    
    return ResourceMetadata(
        resource_name="proposals",
        display_name="CapEx Proposals",
        description="Capital expenditure proposals and requests",
        
        # Search configuration
        search=SearchMetadata(
            fields=["proposal_no", "name", "description", "justification"],
            field_labels={
                "proposal_no": "Proposal Number",
                "name": "Proposal Name",
                "description": "Description",
                "justification": "Justification"
            },
            case_sensitive=False,
            partial_match=True,
            min_length=2,
            examples=[
                "CAPEX-2025",
                "airport lighting",
                "infrastructure upgrade"
            ]
        ),
        
        # Filter configuration
        filters=[
            # Status filter
            FilterDescriptor(
                key="status",
                label="Status",
                type=FilterType.ENUM,
                description="Filter by proposal status",
                config={
                    "options": [
                        {"value": "draft", "label": "Draft", "icon": "📝"},
                        {"value": "submitted", "label": "Submitted", "icon": "📤"},
                        {"value": "approved", "label": "Approved", "icon": "✅"},
                        {"value": "rejected", "label": "Rejected", "icon": "❌"},
                        {"value": "on_hold", "label": "On Hold", "icon": "⏸️"}
                    ],
                    "multiple": True,
                    "show_all": True
                }
            ),
            
            # Priority filter
            FilterDescriptor(
                key="priority",
                label="Priority",
                type=FilterType.ENUM,
                config={
                    "options": [
                        {"value": "critical", "label": "Critical"},
                        {"value": "high", "label": "High"},
                        {"value": "medium", "label": "Medium"},
                        {"value": "low", "label": "Low"}
                    ]
                }
            ),
            
            # Category filter
            FilterDescriptor(
                key="category",
                label="Category",
                type=FilterType.ENUM,
                description="Budgeted or Non-budgeted",
                config={
                    "options": [
                        {"value": "budgeted", "label": "Budgeted"},
                        {"value": "non_budgeted", "label": "Non-Budgeted"}
                    ]
                }
            ),
            
            # Amount range filter
            FilterDescriptor(
                key="amount",
                label="Proposal Amount",
                type=FilterType.NUMBER,
                description="Filter by proposal amount",
                config={
                    "min": 0,
                    "max": 100000000,
                    "range": True,
                    "format": "currency",
                    "currency": "INR"
                }
            ),
            
            # Department filter (reference)
            FilterDescriptor(
                key="department_id",
                label="Department",
                type=FilterType.REFERENCE,
                description="Filter by department",
                config={
                    "resource": "departments",
                    "endpoint": "/api/v1/departments",
                    "display_field": "name",
                    "value_field": "id",
                    "searchable": True
                }
            ),
            
            # Created date range
            FilterDescriptor(
                key="created_date",
                label="Created Date",
                type=FilterType.DATE_RANGE,
                description="Filter by creation date",
                config={
                    "presets": [
                        {"label": "Last 7 days", "value": "last_7_days"},
                        {"label": "Last 30 days", "value": "last_30_days"},
                        {"label": "This Month", "value": "this_month"},
                        {"label": "This Quarter", "value": "this_quarter"},
                        {"label": "This Year", "value": "this_year"}
                    ],
                    "include_time": False
                }
            ),
            
            # AOP Project filter (reference)
            FilterDescriptor(
                key="aop_project_id",
                label="AOP Project",
                type=FilterType.REFERENCE,
                description="Filter by AOP project",
                config={
                    "resource": "aop_projects",
                    "endpoint": "/api/v1/playbooks/{playbook_slug}/aop/projects",
                    "display_field": "project_name",
                    "value_field": "id",
                    "searchable": True
                }
            )
        ],
        
        # Sortable fields
        sortable_fields=[
            {"key": "created_at", "label": "Created Date", "default_order": "desc"},
            {"key": "updated_at", "label": "Last Updated", "default_order": "desc"},
            {"key": "proposal_no", "label": "Proposal Number", "default_order": "asc"},
            {"key": "amount", "label": "Amount", "default_order": "desc"},
            {"key": "priority", "label": "Priority", "default_order": "desc"}
        ],
        
        # Default settings
        defaults={
            "page_size": 20,
            "sort_by": "created_at",
            "sort_order": "desc"
        }
    )


# Register on module load
filter_metadata_service.register_resource(
    "proposals",
    get_proposal_metadata()
)
```

### Step 3: Create Metadata Router

**Location**: `api_gateway/routers/metadata/filter_metadata.py`

```python
"""
Metadata Router

Provides metadata endpoints for all resources.
"""

from fastapi import APIRouter, HTTPException, Depends
from api_gateway.dependencies.auth import CurrentUser, get_current_user
from api_gateway.dependencies.service_handler import ServiceHandler
from core_platform.services.metadata.filter_metadata_service import filter_metadata_service
from typing import Dict, Any

router = APIRouter(prefix="/metadata", tags=["Metadata"])


@router.get("/resources")
async def list_resources(
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    List all resources that have metadata available.
    
    Returns a directory of resources with their display names.
    """
    # This would list all registered resources
    resources = [
        {"name": "proposals", "display_name": "CapEx Proposals", "path": "/proposals"},
        {"name": "approvals", "display_name": "Approvals", "path": "/approvals"},
        {"name": "departments", "display_name": "Departments", "path": "/departments"},
        {"name": "users", "display_name": "Users", "path": "/users"},
        # ... more resources
    ]
    
    return {
        "success": True,
        "data": resources,
        "message": f"Found {len(resources)} resources"
    }


@router.get("/{resource_name}")
async def get_resource_metadata(
    resource_name: str,
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get metadata for a specific resource.
    
    Returns search fields, available filters, and sortable fields.
    """
    metadata = filter_metadata_service.get_metadata(resource_name)
    
    if not metadata:
        raise HTTPException(
            status_code=404,
            detail=f"Metadata not found for resource: {resource_name}"
        )
    
    return {
        "success": True,
        "data": filter_metadata_service.to_api_response(metadata),
        "message": f"Metadata retrieved for {resource_name}"
    }
```

### Step 4: Update Existing Routers to Use Metadata

**Example Enhancement to Proposal Router**:

```python
# Add metadata endpoint
@router.get("/search/metadata")
async def get_proposal_search_metadata(
    current_user: CurrentUser = Depends(get_current_user)
) -> Dict[str, Any]:
    """
    Get search and filter metadata for proposals.
    
    Frontend can use this to build dynamic filter UI.
    """
    metadata = filter_metadata_service.get_metadata("proposals")
    
    return {
        "success": True,
        "data": filter_metadata_service.to_api_response(metadata),
        "message": "Proposal search metadata retrieved"
    }
```

---

## Frontend Integration Guide

### Step 1: Create Metadata Hook

**Location**: `apps/admin/src/hooks/useResourceMetadata.ts`

```typescript
import { useQuery } from '@tanstack/react-query';

interface ResourceMetadata {
  resource: {
    name: string;
    display_name: string;
    description?: string;
  };
  search: {
    fields: string[];
    field_labels: Record<string, string>;
    behavior: {
      case_sensitive: boolean;
      partial_match: boolean;
      min_length?: number;
    };
    examples?: string[];
  };
  filters: FilterDescriptor[];
  sortable_fields: SortableField[];
  defaults: {
    page_size: number;
    sort_by?: string;
    sort_order?: 'asc' | 'desc';
  };
}

interface FilterDescriptor {
  key: string;
  label: string;
  type: FilterType;
  description?: string;
  required?: boolean;
  default_value?: any;
  config: any;
}

type FilterType = 
  | 'enum' 
  | 'multi-enum' 
  | 'boolean' 
  | 'text' 
  | 'number' 
  | 'date' 
  | 'date-range' 
  | 'reference' 
  | 'custom';

interface SortableField {
  key: string;
  label: string;
  default_order?: 'asc' | 'desc';
}

export function useResourceMetadata(resourceName: string) {
  return useQuery({
    queryKey: ['metadata', resourceName],
    queryFn: async () => {
      const response = await fetch(`/api/v1/metadata/${resourceName}`);
      if (!response.ok) throw new Error('Failed to fetch metadata');
      const result = await response.json();
      return result.data as ResourceMetadata;
    },
    staleTime: 5 * 60 * 1000, // 5 minutes
    cacheTime: 10 * 60 * 1000, // 10 minutes
  });
}
```

### Step 2: Create Dynamic Filter Components

**Location**: `apps/admin/src/components/filters/DynamicFilterBar.tsx`

```typescript
import React from 'react';
import { useResourceMetadata } from '@/hooks/useResourceMetadata';
import { 
  EnumFilter, 
  NumberFilter, 
  DateRangeFilter, 
  ReferenceFilter 
} from './filter-types';

interface DynamicFilterBarProps {
  resourceName: string;
  onFilterChange: (filters: Record<string, any>) => void;
  initialFilters?: Record<string, any>;
}

export function DynamicFilterBar({ 
  resourceName, 
  onFilterChange, 
  initialFilters = {} 
}: DynamicFilterBarProps) {
  const { data: metadata, isLoading } = useResourceMetadata(resourceName);
  const [filters, setFilters] = React.useState(initialFilters);

  if (isLoading) return <div>Loading filters...</div>;
  if (!metadata) return null;

  const handleFilterChange = (key: string, value: any) => {
    const newFilters = { ...filters, [key]: value };
    setFilters(newFilters);
    onFilterChange(newFilters);
  };

  return (
    <div className="flex gap-4 flex-wrap">
      {metadata.filters.map((filter) => {
        switch (filter.type) {
          case 'enum':
          case 'multi-enum':
            return (
              <EnumFilter
                key={filter.key}
                filter={filter}
                value={filters[filter.key]}
                onChange={(value) => handleFilterChange(filter.key, value)}
              />
            );
          
          case 'number':
            return (
              <NumberFilter
                key={filter.key}
                filter={filter}
                value={filters[filter.key]}
                onChange={(value) => handleFilterChange(filter.key, value)}
              />
            );
          
          case 'date-range':
            return (
              <DateRangeFilter
                key={filter.key}
                filter={filter}
                value={filters[filter.key]}
                onChange={(value) => handleFilterChange(filter.key, value)}
              />
            );
          
          case 'reference':
            return (
              <ReferenceFilter
                key={filter.key}
                filter={filter}
                value={filters[filter.key]}
                onChange={(value) => handleFilterChange(filter.key, value)}
              />
            );
          
          default:
            return null;
        }
      })}
    </div>
  );
}
```

### Step 3: Create Search Component

**Location**: `apps/admin/src/components/search/DynamicSearchBar.tsx`

```typescript
import React from 'react';
import { Search } from 'lucide-react';
import { Input } from '@synteraiq/design-system';
import { useResourceMetadata } from '@/hooks/useResourceMetadata';

interface DynamicSearchBarProps {
  resourceName: string;
  onSearch: (term: string) => void;
  placeholder?: string;
}

export function DynamicSearchBar({ 
  resourceName, 
  onSearch, 
  placeholder 
}: DynamicSearchBarProps) {
  const { data: metadata } = useResourceMetadata(resourceName);
  const [searchTerm, setSearchTerm] = React.useState('');

  const searchableFieldLabels = metadata?.search.field_labels || {};
  const searchFields = Object.values(searchableFieldLabels).join(', ');

  const defaultPlaceholder = placeholder || 
    `Search by ${searchFields}...`;

  const handleSearch = (value: string) => {
    setSearchTerm(value);
    
    // Debounce search
    const timer = setTimeout(() => {
      if (value.length >= (metadata?.search.behavior.min_length || 0)) {
        onSearch(value);
      } else if (value.length === 0) {
        onSearch('');
      }
    }, 300);

    return () => clearTimeout(timer);
  };

  return (
    <div className="relative">
      <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-gray-400" />
      <Input
        value={searchTerm}
        onChange={(e) => handleSearch(e.target.value)}
        placeholder={defaultPlaceholder}
        className="pl-10"
      />
      {metadata?.search.examples && (
        <div className="text-xs text-gray-500 mt-1">
          Examples: {metadata.search.examples.join(', ')}
        </div>
      )}
    </div>
  );
}
```

### Step 4: Use in List Pages

**Location**: `apps/admin/app/[slug]/proposals/page.tsx`

```typescript
import { DynamicFilterBar } from '@/components/filters/DynamicFilterBar';
import { DynamicSearchBar } from '@/components/search/DynamicSearchBar';
import { useProposals } from '@/features/proposals/api/useProposals';

export default function ProposalsPage() {
  const [filters, setFilters] = React.useState({});
  const [searchTerm, setSearchTerm] = React.useState('');
  const [page, setPage] = React.useState(1);

  const { data, isLoading } = useProposals({
    page,
    page_size: 20,
    search: searchTerm,
    ...filters
  });

  return (
    <IQPanelView>
      <div className="space-y-4">
        {/* Search Bar - dynamically built */}
        <DynamicSearchBar
          resourceName="proposals"
          onSearch={setSearchTerm}
        />

        {/* Filter Bar - dynamically built */}
        <DynamicFilterBar
          resourceName="proposals"
          onFilterChange={setFilters}
          initialFilters={filters}
        />

        {/* Results */}
        <LinearTable
          data={data?.data || []}
          columns={proposalColumns}
          loading={isLoading}
        />

        {/* Pagination */}
        <Pagination
          page={page}
          totalPages={data?.meta.pagination.total_pages || 1}
          onPageChange={setPage}
        />
      </div>
    </IQPanelView>
  );
}
```

---

## Examples

### Example 1: Proposals Metadata Response

```json
{
  "success": true,
  "data": {
    "resource": {
      "name": "proposals",
      "display_name": "CapEx Proposals",
      "description": "Capital expenditure proposals and requests"
    },
    "search": {
      "fields": ["proposal_no", "name", "description", "justification"],
      "field_labels": {
        "proposal_no": "Proposal Number",
        "name": "Proposal Name",
        "description": "Description",
        "justification": "Justification"
      },
      "behavior": {
        "case_sensitive": false,
        "partial_match": true,
        "min_length": 2
      },
      "examples": ["CAPEX-2025", "airport lighting"]
    },
    "filters": [
      {
        "key": "status",
        "label": "Status",
        "type": "enum",
        "description": "Filter by proposal status",
        "config": {
          "options": [
            {"value": "draft", "label": "Draft", "icon": "📝"},
            {"value": "submitted", "label": "Submitted", "icon": "📤"},
            {"value": "approved", "label": "Approved", "icon": "✅"}
          ],
          "multiple": true,
          "show_all": true
        }
      },
      {
        "key": "amount",
        "label": "Proposal Amount",
        "type": "number",
        "description": "Filter by proposal amount",
        "config": {
          "min": 0,
          "max": 100000000,
          "range": true,
          "format": "currency",
          "currency": "INR"
        }
      },
      {
        "key": "department_id",
        "label": "Department",
        "type": "reference",
        "config": {
          "resource": "departments",
          "endpoint": "/api/v1/departments",
          "display_field": "name",
          "value_field": "id",
          "searchable": true
        }
      }
    ],
    "sortable_fields": [
      {"key": "created_at", "label": "Created Date", "default_order": "desc"},
      {"key": "amount", "label": "Amount", "default_order": "desc"}
    ],
    "defaults": {
      "page_size": 20,
      "sort_by": "created_at",
      "sort_order": "desc"
    }
  },
  "message": "Metadata retrieved for proposals"
}
```

### Example 2: Users Metadata Response

```json
{
  "success": true,
  "data": {
    "resource": {
      "name": "users",
      "display_name": "Users"
    },
    "search": {
      "fields": ["email", "first_name", "last_name"],
      "field_labels": {
        "email": "Email",
        "first_name": "First Name",
        "last_name": "Last Name"
      },
      "behavior": {
        "case_sensitive": false,
        "partial_match": true
      }
    },
    "filters": [
      {
        "key": "status",
        "label": "Status",
        "type": "enum",
        "config": {
          "options": [
            {"value": "active", "label": "Active"},
            {"value": "inactive", "label": "Inactive"}
          ]
        }
      },
      {
        "key": "role",
        "label": "Role",
        "type": "reference",
        "config": {
          "resource": "roles",
          "endpoint": "/api/v1/roles",
          "display_field": "name",
          "value_field": "id",
          "searchable": true
        }
      },
      {
        "key": "created_after",
        "label": "Joined After",
        "type": "date",
        "config": {
          "include_time": false
        }
      }
    ],
    "sortable_fields": [
      {"key": "email", "label": "Email", "default_order": "asc"},
      {"key": "created_at", "label": "Join Date", "default_order": "desc"}
    ],
    "defaults": {
      "page_size": 50,
      "sort_by": "email",
      "sort_order": "asc"
    }
  }
}
```

---

## Benefits

### For Backend Developers

1. ✅ **Centralized Configuration**: Define filters once, reuse everywhere
2. ✅ **Type Safety**: Strongly typed filter descriptors
3. ✅ **Self-Documenting**: Metadata serves as API documentation
4. ✅ **Easy to Extend**: Add new filters by updating metadata only
5. ✅ **Consistent Validation**: Filter validation rules in one place

### For Frontend Developers

1. ✅ **Dynamic UI**: Build filter UI automatically from metadata
2. ✅ **No Hardcoding**: No need to know filter options upfront
3. ✅ **Consistent UX**: Same filter components across all pages
4. ✅ **Type Safe**: Generate TypeScript types from metadata
5. ✅ **Less Code**: Reusable filter components

### For Product/Business

1. ✅ **Faster Development**: New filters don't require frontend changes
2. ✅ **Better UX**: Consistent filtering experience everywhere
3. ✅ **Easy Discovery**: Users can see all available filters
4. ✅ **Flexibility**: Easy to A/B test different filter combinations
5. ✅ **Maintainability**: Single source of truth for filter logic

---

## Migration Strategy

### Phase 1: Foundation (Week 1-2)

1. ✅ Create metadata service and base infrastructure
2. ✅ Define metadata for 2-3 core resources (proposals, users, departments)
3. ✅ Create metadata router
4. ✅ Build frontend hooks and base components

### Phase 2: Pilot (Week 3-4)

1. ✅ Implement in 1-2 list pages (proposals, users)
2. ✅ Gather feedback from team
3. ✅ Refine API contracts and components
4. ✅ Document learnings

### Phase 3: Rollout (Week 5-8)

1. ✅ Define metadata for remaining resources
2. ✅ Migrate existing list pages
3. ✅ Update frontend components library
4. ✅ Train team on new patterns

### Phase 4: Enhancement (Week 9+)

1. ✅ Add advanced filter types (custom filters)
2. ✅ Implement saved filters/presets
3. ✅ Add filter analytics
4. ✅ Build filter templates

---

## Technical Considerations

### Caching Strategy

1. **Backend**: Cache metadata responses (5-10 minutes)
2. **Frontend**: Use React Query with 5-minute stale time
3. **Invalidation**: Invalidate on metadata updates (rare)

### Performance

1. **Lazy Loading**: Load filter options on demand
2. **Debouncing**: Debounce search and filter changes
3. **Pagination**: Always use pagination with filters
4. **Indexing**: Ensure database indexes on filterable columns

### Security

1. **Authorization**: Check permissions before returning metadata
2. **Validation**: Validate all filter values on backend
3. **SQL Injection**: Use parameterized queries
4. **Rate Limiting**: Apply rate limits to metadata endpoints

### Testing

1. **Unit Tests**: Test metadata service logic
2. **Integration Tests**: Test metadata + search flow
3. **E2E Tests**: Test filter UI interactions
4. **Performance Tests**: Test with large datasets

---

## Future Enhancements

### Saved Filters

Allow users to save filter combinations:

```typescript
POST /api/v1/metadata/proposals/saved-filters
{
  "name": "My High Priority Proposals",
  "filters": {
    "status": "submitted",
    "priority": "high"
  }
}
```

### Filter Analytics

Track which filters are most used:

```typescript
GET /api/v1/metadata/proposals/analytics
{
  "most_used_filters": ["status", "department_id"],
  "popular_combinations": [
    {"status": "draft", "priority": "high"}
  ]
}
```

### Advanced Search

Support complex queries:

```typescript
{
  "search": "airport lighting",
  "advanced": {
    "match_type": "all", // "all" | "any"
    "fields": ["name", "description"],
    "fuzzy": true
  }
}
```

### Filter Templates

Predefined filter sets for common use cases:

```json
{
  "templates": [
    {
      "name": "My Pending Approvals",
      "filters": {"status": "submitted", "assigned_to": "{current_user}"}
    },
    {
      "name": "High Value This Quarter",
      "filters": {"amount_min": 1000000, "created_date": "this_quarter"}
    }
  ]
}
```

---

## Conclusion

This generic search and filter metadata system provides a scalable, maintainable solution for dynamic filtering across all resources. By exposing capabilities through metadata APIs, we enable frontend applications to build consistent, powerful search experiences without hardcoding filter logic.

**Next Steps:**
1. Review and approve this design
2. Start with Phase 1 implementation
3. Pilot with 1-2 resources
4. Iterate and roll out

**Questions to Consider:**
- Which resources should we start with?
- Are there any custom filter types we need?
- Should we support filter templates from day one?
- What's the priority level for this feature?

