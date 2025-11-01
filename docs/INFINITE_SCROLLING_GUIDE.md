# Infinite Scrolling Implementation Guide

## Backend Support (Already Done! ✅)

Our pagination helper (`api_gateway/utils/pagination_helper.py`) **already supports infinite scrolling** out of the box. No backend changes needed!

### Why It Works

The current page-based pagination provides all the data needed for infinite scrolling:

```json
{
  "success": true,
  "data": [...items...],
  "message": "Found 20 items",
  "meta": {
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total": 150,
      "total_pages": 8,
      "has_next": true,  // ← Frontend uses this!
      "has_prev": false
    }
  }
}
```

---

## Frontend Implementation

### React Example (with React Query)

```typescript
import { useInfiniteQuery } from '@tanstack/react-query';
import { useInView } from 'react-intersection-observer';

interface PaginatedResponse<T> {
  success: boolean;
  data: T[];
  meta: {
    pagination: {
      page: number;
      page_size: number;
      total: number;
      has_next: boolean;
      has_prev: boolean;
    };
  };
}

function useInfiniteProposals(filters: any) {
  return useInfiniteQuery({
    queryKey: ['proposals', filters],
    queryFn: async ({ pageParam = 1 }) => {
      const params = new URLSearchParams({
        page: pageParam.toString(),
        page_size: '20',
        ...filters,
      });
      
      const response = await fetch(`/api/v1/proposals?${params}`);
      return response.json() as Promise<PaginatedResponse<Proposal>>;
    },
    getNextPageParam: (lastPage) => {
      // Use has_next from our pagination helper
      return lastPage.meta.pagination.has_next 
        ? lastPage.meta.pagination.page + 1 
        : undefined;
    },
  });
}

function ProposalList() {
  const { ref, inView } = useInView();
  
  const {
    data,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
    isLoading,
  } = useInfiniteProposals({ status: 'draft' });

  // Auto-fetch when scrolling to bottom
  React.useEffect(() => {
    if (inView && hasNextPage && !isFetchingNextPage) {
      fetchNextPage();
    }
  }, [inView, hasNextPage, isFetchingNextPage, fetchNextPage]);

  if (isLoading) return <div>Loading...</div>;

  return (
    <div>
      {data?.pages.map((page, i) => (
        <React.Fragment key={i}>
          {page.data.map((proposal) => (
            <ProposalCard key={proposal.id} proposal={proposal} />
          ))}
        </React.Fragment>
      ))}
      
      {/* Trigger element for loading more */}
      <div ref={ref} className="h-10 flex items-center justify-center">
        {isFetchingNextPage && <Spinner />}
      </div>
      
      {!hasNextPage && (
        <div className="text-center text-gray-500 py-4">
          No more items
        </div>
      )}
    </div>
  );
}
```

---

### Vanilla JavaScript Example

```javascript
class InfiniteScroller {
  constructor(apiEndpoint, container, renderItem) {
    this.apiEndpoint = apiEndpoint;
    this.container = container;
    this.renderItem = renderItem;
    this.currentPage = 1;
    this.loading = false;
    this.hasMore = true;
    
    this.init();
  }
  
  init() {
    // Initial load
    this.loadMore();
    
    // Setup scroll listener
    window.addEventListener('scroll', () => {
      if (this.shouldLoadMore()) {
        this.loadMore();
      }
    });
  }
  
  shouldLoadMore() {
    const scrollPosition = window.innerHeight + window.scrollY;
    const threshold = document.body.offsetHeight - 500; // 500px before bottom
    
    return !this.loading && this.hasMore && scrollPosition >= threshold;
  }
  
  async loadMore() {
    if (this.loading || !this.hasMore) return;
    
    this.loading = true;
    this.showLoader();
    
    try {
      const response = await fetch(
        `${this.apiEndpoint}?page=${this.currentPage}&page_size=20`
      );
      const result = await response.json();
      
      if (result.success) {
        // Render items
        result.data.forEach(item => {
          const element = this.renderItem(item);
          this.container.appendChild(element);
        });
        
        // Update state from pagination meta
        this.hasMore = result.meta.pagination.has_next;
        this.currentPage++;
      }
    } catch (error) {
      console.error('Failed to load more:', error);
    } finally {
      this.loading = false;
      this.hideLoader();
    }
  }
  
  showLoader() {
    // Add loading indicator
  }
  
  hideLoader() {
    // Remove loading indicator
  }
}

// Usage
const scroller = new InfiniteScroller(
  '/api/v1/proposals',
  document.getElementById('proposal-list'),
  (proposal) => {
    const div = document.createElement('div');
    div.className = 'proposal-card';
    div.innerHTML = `<h3>${proposal.name}</h3>`;
    return div;
  }
);
```

---

## API Endpoints That Support Infinite Scrolling

### ✅ Ready to Use

All these endpoints support infinite scrolling out of the box:

**CapEx:**
- `GET /api/v1/playbooks/{slug}/aop/projects` - AOP projects
- `GET /api/v1/playbooks/{slug}/proposals/search` - Proposals
- `GET /api/v1/playbooks/{slug}/approvals/search` - Approvals
- `GET /api/v1/playbooks/{slug}/approval-matrices` - Approval matrices
- `GET /api/v1/playbooks/{slug}/attachments` - Attachments

**Core:**
- `GET /api/v1/departments` - Departments
- `GET /api/v1/workspaces` - Workspaces
- `GET /api/v1/users` - Users
- `GET /api/v1/roles` - Roles
- `GET /api/v1/accounts` - Accounts

---

## Query Parameters

All endpoints accept these parameters:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | integer | 1 | Page number (starts at 1) |
| `page_size` | integer | 20 | Items per page (max 100) |
| `search` | string | - | Search term (varies by endpoint) |
| Additional filters | various | - | Entity-specific filters |

---

## Response Format

Every paginated endpoint returns the same structure:

```typescript
interface PaginatedResponse<T> {
  success: boolean;
  data: T[];
  message: string;
  meta: {
    pagination: {
      page: number;           // Current page
      page_size: number;      // Items per page
      total: number;          // Total items across all pages
      total_pages: number;    // Total pages
      has_next: boolean;      // ← Use this for infinite scroll!
      has_prev: boolean;      // For "load previous" feature
    };
    filters_applied?: {       // Active filters
      [key: string]: any;
    };
  };
}
```

---

## Performance Tips

### 1. **Optimal Page Size**
```javascript
// Mobile: Smaller pages for faster load
page_size: 10

// Desktop: Larger pages for fewer requests
page_size: 30

// Lists with images: Smaller pages
page_size: 15
```

### 2. **Virtualization for Long Lists**
For very long lists (1000+ items), use virtualization libraries:
- **React:** `react-virtual`, `react-window`
- **Vue:** `vue-virtual-scroller`
- **Angular:** `@angular/cdk/scrolling`

### 3. **Caching**
```javascript
// React Query automatically caches pages
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60 * 1000, // 5 minutes
      cacheTime: 10 * 60 * 1000, // 10 minutes
    },
  },
});
```

### 4. **Preload Next Page**
```javascript
// Preload next page when user reaches 80% of current page
if (scrollPercentage > 80 && hasNextPage) {
  prefetchNextPage();
}
```

---

## Advanced: Cursor-Based Pagination

For real-time data or very large datasets, we can add cursor-based pagination:

### Backend (Future Enhancement)

```python
def build_cursor_paginated_response(
    handler,
    data: List[Any],
    message: str,
    cursor: Optional[str],
    next_cursor: Optional[str],
    has_more: bool
):
    return handler.success_response(
        data=data,
        message=message,
        meta={
            "pagination": {
                "cursor": cursor,
                "next_cursor": next_cursor,
                "has_more": has_more
            }
        }
    )
```

### Frontend Usage

```javascript
const { data, fetchNextPage } = useInfiniteQuery({
  queryKey: ['proposals'],
  queryFn: async ({ pageParam }) => {
    const url = pageParam 
      ? `/api/v1/proposals?cursor=${pageParam}`
      : '/api/v1/proposals';
    return fetch(url).then(r => r.json());
  },
  getNextPageParam: (lastPage) => lastPage.meta.pagination.next_cursor,
});
```

---

## Testing Infinite Scrolling

```javascript
// Test in browser console
async function testInfiniteScroll() {
  let page = 1;
  let hasMore = true;
  let totalItems = 0;
  
  while (hasMore && page <= 5) { // Test first 5 pages
    const response = await fetch(
      `/api/v1/proposals?page=${page}&page_size=20`
    );
    const result = await response.json();
    
    console.log(`Page ${page}:`, {
      items: result.data.length,
      has_next: result.meta.pagination.has_next,
      total: result.meta.pagination.total
    });
    
    totalItems += result.data.length;
    hasMore = result.meta.pagination.has_next;
    page++;
  }
  
  console.log('Total items loaded:', totalItems);
}

testInfiniteScroll();
```

---

## Summary

✅ **Backend is ready** - No changes needed!  
✅ **Use `has_next` flag** - To know when to stop loading  
✅ **Simple page-based** - Just increment page number  
✅ **Consistent format** - All endpoints return same structure  
✅ **Production ready** - Tested and optimized  

Start building your infinite scroll UI today! 🚀

