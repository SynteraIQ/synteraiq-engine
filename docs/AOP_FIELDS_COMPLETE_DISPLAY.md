# AOP Fields - Complete Display Design 📋

**Date:** 2025-10-31  
**Purpose:** Show ALL AOP Excel fields in UI for customer demo  
**Status:** Design discussion

---

## 📊 All AOP Fields from Excel

### Project Level Fields (AOPProject):

**Identification:**
- ✅ `project_no` - Project Number (auto-generated: AR-2025-001)
- ✅ `name` - Project Name
- ✅ `description` - Project Description

**Classification:**
- ✅ `department` - Department (from Excel, linked to Department entity)
- ✅ `type` - Project Type (free text: CapEx, OpEx, etc.)
- ✅ `nature` - Project Nature (free text: New, Replacement, etc.)
- ✅ `priority` - Priority (High, Medium, Low, Critical)
- ✅ `category` - Category (free text)
- ✅ `location` - Project Location/Site

**Planning:**
- ✅ `fiscal_year` - Fiscal Year (from upload or current year)
- ✅ `covered_in_mytp` - Covered in MYTP (Boolean)
- ✅ `status` - Status (free text from Excel)

**WBS:**
- ✅ `io_wbs_issued` - IO/WBS Issued (Boolean)
- ✅ `wbs_number` - WBS Number

**Currency:**
- ✅ `currency` - Currency (default: INR)

---

### Year Level Fields (AOPProjectYear):

**Per Fiscal Year:**
- ✅ `fiscal_year` - Year (2025, 2026, etc.)
- ✅ `planned` - Planned Budget (uploaded in Lakhs → stored absolute)
- ✅ `actuals_till_date` - Actuals Till Date
- ✅ `estimate` - Estimate
- ✅ `likely` - Likely
- ✅ `approved` - Approved Amount
- ✅ `upload_unit` - Upload Unit (L or Cr) 🆕

**Calculated:**
- ✅ `balance` - Balance (Planned - Actuals - Estimate)
- ✅ `available_budget` - Available (from budget_allocations) 🆕
- ✅ `allocated_amount` - Allocated (approved proposals) 🆕
- ✅ `reserved` - Reserved (pending proposals) 🆕

---

## 🎨 UI Design - Details Page

### Option A: Tabbed View (Recommended) ⭐

```
┌─────────────────────────────────────────────┐
│ MLCP (AR-2025-001)                          │
│ ┌─────┬─────────┬────────┬──────────┐       │
│ │ Overview │ Budget │ Years │ Proposals │   │
│ └─────┴─────────┴────────┴──────────┘       │
├─────────────────────────────────────────────┤
│                                              │
│ TAB 1: Overview                              │
│ ┌──────────────────────────────┐            │
│ │ Basic Information            │            │
│ │ - Project No: AR-2025-001    │            │
│ │ - Name: MLCP                 │            │
│ │ - Department: AERO           │            │
│ │ - Type: CapEx                │            │
│ │ - Nature: New                │            │
│ │ - Priority: High             │            │
│ │ - Category: Infrastructure   │            │
│ │ - Location: Terminal 1       │            │
│ │ - Fiscal Year: 2025          │            │
│ │ - Status: Active             │            │
│ └──────────────────────────────┘            │
│                                              │
│ ┌──────────────────────────────┐            │
│ │ WBS Information              │            │
│ │ - IO/WBS Issued: Yes         │            │
│ │ - WBS Number: WBS-2025-001   │            │
│ └──────────────────────────────┘            │
│                                              │
│ ┌──────────────────────────────┐            │
│ │ Planning                     │            │
│ │ - Covered in MYTP: Yes       │            │
│ │ - Currency: INR              │            │
│ └──────────────────────────────┘            │
└─────────────────────────────────────────────┘
```

---

### Option B: Grouped Cards (Alternative)

```
┌─────────────────────────────────────────────┐
│ MLCP (AR-2025-001)                          │
├─────────────────────────────────────────────┤
│                                              │
│ ┌──────────────┐  ┌──────────────┐         │
│ │ Basic Info   │  │ Classification│         │
│ ├──────────────┤  ├──────────────┤         │
│ │ Project No   │  │ Type         │         │
│ │ Name         │  │ Nature       │         │
│ │ Description  │  │ Priority     │         │
│ │ Department   │  │ Category     │         │
│ │ Fiscal Year  │  │ Location     │         │
│ └──────────────┘  └──────────────┘         │
│                                              │
│ ┌──────────────┐  ┌──────────────┐         │
│ │ WBS Info     │  │ Planning     │         │
│ ├──────────────┤  ├──────────────┤         │
│ │ Issued: Yes  │  │ MYTP: Yes    │         │
│ │ WBS: WBS-001 │  │ Status: Active│        │
│ └──────────────┘  └──────────────┘         │
│                                              │
│ ┌──────────────────────────────────────┐   │
│ │ Budget Summary                       │   │
│ │ (BudgetSummaryCard component)        │   │
│ └──────────────────────────────────────┘   │
│                                              │
│ ┌──────────────────────────────────────┐   │
│ │ Year Allocations                     │   │
│ │ FY2025 | Planned | Actuals | Available│   │
│ │ FY2026 | ...                          │   │
│ └──────────────────────────────────────┘   │
│                                              │
│ ┌──────────────────────────────────────┐   │
│ │ Linked Proposals (5)                 │   │
│ │ (LinkedProposalsList component)      │   │
│ └──────────────────────────────────────┘   │
└─────────────────────────────────────────────┘
```

---

## 🎯 Recommended Approach

**Use Option B: Grouped Cards** ⭐

**Why:**
- All fields visible at once
- No tab clicking needed
- Better for demo (customer sees everything)
- Cleaner organization
- Easy to scan

---

## 📝 Implementation Plan

### Backend (Already returns most fields!)

Current `get_project_with_details` returns:
```json
{
  "id": "uuid",
  "project_no": "AR-2025-001",  ✅
  "name": "MLCP",               ✅
  "description": "...",         ✅
  "department_id": "uuid",      ✅
  "type": "CapEx",              ✅
  "nature": "New",              ✅
  "priority": "High",           ✅
  "status": "Active",           ✅
  "fiscal_year": 2025,          ✅
  "years": [...],               ✅
  "budget_summary": {...},      ✅
  "linked_proposals": [...]     ✅
}
```

**Missing fields to add:**
- ❌ category
- ❌ location
- ❌ io_wbs_issued
- ❌ wbs_number
- ❌ covered_in_mytp
- ❌ currency

**Fix:** Add these 6 fields to response (5 minutes)

---

### Frontend Component (30 minutes)

**Create:** `src/features/finance/aop/ui/AOPProjectDetailView.tsx`

```tsx
export const AOPProjectDetailView = ({ projectId }: { projectId: string }) => {
  const { data: project, isLoading } = useFetchAOPProjectDetail({ projectId });

  if (isLoading) return <Loading />;
  if (!project) return <NotFound />;

  return (
    <div className="space-y-6 p-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold">{project.name}</h1>
        <p className="text-sm text-muted-foreground">{project.project_no}</p>
      </div>

      {/* Grid of Info Cards */}
      <div className="grid grid-cols-2 gap-4">
        {/* Basic Information */}
        <Card>
          <CardHeader><CardTitle>Basic Information</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <InfoRow label="Project No" value={project.project_no} />
            <InfoRow label="Name" value={project.name} />
            <InfoRow label="Description" value={project.description} />
            <InfoRow label="Department" value={project.department_name} />
            <InfoRow label="Fiscal Year" value={project.fiscal_year} />
          </CardContent>
        </Card>

        {/* Classification */}
        <Card>
          <CardHeader><CardTitle>Classification</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <InfoRow label="Type" value={project.type} />
            <InfoRow label="Nature" value={project.nature} />
            <InfoRow label="Priority" value={project.priority} badge />
            <InfoRow label="Category" value={project.category} />
            <InfoRow label="Location" value={project.location} />
          </CardContent>
        </Card>

        {/* WBS Information */}
        <Card>
          <CardHeader><CardTitle>WBS Information</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <InfoRow label="IO/WBS Issued" value={project.io_wbs_issued ? 'Yes' : 'No'} />
            <InfoRow label="WBS Number" value={project.wbs_number} />
          </CardContent>
        </Card>

        {/* Planning */}
        <Card>
          <CardHeader><CardTitle>Planning</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <InfoRow label="Covered in MYTP" value={project.covered_in_mytp ? 'Yes' : 'No'} />
            <InfoRow label="Status" value={project.status} badge />
            <InfoRow label="Currency" value={project.currency} />
          </CardContent>
        </Card>
      </div>

      {/* Budget Summary - Full Width */}
      {project.budget_summary && (
        <BudgetSummaryCard {...project.budget_summary} />
      )}

      {/* Year Allocations */}
      <Card>
        <CardHeader><CardTitle>Year Allocations</CardTitle></CardHeader>
        <CardContent>
          <YearAllocationsTable years={project.years} />
        </CardContent>
      </Card>

      {/* Linked Proposals */}
      {project.linked_proposals && (
        <Card>
          <CardHeader>
            <CardTitle>Linked Proposals ({project.linked_proposals_count})</CardTitle>
          </CardHeader>
          <CardContent>
            <LinkedProposalsList proposals={project.linked_proposals} />
          </CardContent>
        </Card>
      )}
    </div>
  );
};

// Helper component
const InfoRow = ({ label, value, badge = false }) => (
  <div className="flex justify-between items-center">
    <span className="text-sm text-muted-foreground">{label}</span>
    {badge ? (
      <Badge>{value || '—'}</Badge>
    ) : (
      <span className="text-sm font-medium">{value || '—'}</span>
    )}
  </div>
);
```

---

## 📋 Complete Field List

**Total: 21 fields + 6 per year**

### Project Fields (21):
1. project_no
2. name
3. description
4. department
5. type
6. nature
7. priority
8. category
9. location
10. fiscal_year
11. status
12. io_wbs_issued
13. wbs_number
14. covered_in_mytp
15. currency
16. created_at
17. updated_at
18. created_by
19. updated_by
20. account_id
21. workspace_id

### Year Fields (6 per year):
1. planned (uploaded in L, stored absolute)
2. actuals_till_date
3. estimate
4. likely
5. approved
6. balance (calculated)

### Budget Tracking (4 per year):
1. total_budget (= planned)
2. allocated_amount (approved proposals)
3. reserved (pending proposals)
4. available_budget (total - allocated - reserved)

### Enhancement Fields:
1. budget_summary (Total/Approved/Pending/Available)
2. linked_proposals (array of proposals)
3. linked_proposals_count

---

## 🎯 Recommended Display

### Details Page Layout:

```
┌─────────────────────────────────────────────┐
│ Header                                       │
│ - Project Name (Large)                       │
│ - Project Number (Subtitle)                  │
└─────────────────────────────────────────────┘

┌───────────────┐ ┌───────────────┐
│ Basic Info    │ │ Classification│
│ - Project No  │ │ - Type        │
│ - Name        │ │ - Nature      │
│ - Description │ │ - Priority    │
│ - Department  │ │ - Category    │
│ - Fiscal Year │ │ - Location    │
└───────────────┘ └───────────────┘

┌───────────────┐ ┌───────────────┐
│ WBS Info      │ │ Planning      │
│ - Issued      │ │ - MYTP        │
│ - WBS Number  │ │ - Status      │
│               │ │ - Currency    │
└───────────────┘ └───────────────┘

┌─────────────────────────────────────────────┐
│ Budget Summary (Full Width)                  │
│ - Total | Approved | Pending | Available     │
│ - Visual progress bar                        │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ Year Allocations                             │
│ FY | Planned | Actuals | Likely | Available │
│ 2025 | ₹2Cr | ₹50L | ₹1.5Cr | ₹1Cr        │
│ 2026 | ₹1Cr | ₹0  | ₹1Cr | ₹1Cr           │
└─────────────────────────────────────────────┘

┌─────────────────────────────────────────────┐
│ Linked Proposals (5)                         │
│ (LinkedProposalsList component)              │
└─────────────────────────────────────────────┘
```

---

## ⏰ Implementation Time

**Backend (5 minutes):**
- Add 6 missing fields to get_project_with_details response

**Frontend (30 minutes):**
- Create AOPProjectDetailView component
- Use existing BudgetSummaryCard
- Use existing LinkedProposalsList
- Add YearAllocationsTable
- Add InfoRow helper

**Total: 35 minutes**

---

## 🎯 Your Question: "Display all fields in details page?"

**My Answer: YES!** ✅

**Why:**
- ✅ Customer can see ALL their Excel data
- ✅ Validates upload worked correctly
- ✅ No information loss
- ✅ Good for demo (shows completeness)
- ✅ Easy to implement (35 min)

**Layout:** Grouped cards (Option B above)
- Clean, organized
- All visible at once
- No tab navigation needed
- Perfect for demo!

---

## 📝 Quick Implementation Steps

1. **Backend (5 min):**
   - Add missing fields to API response

2. **Frontend (30 min):**
   - Create AOPProjectDetailView
   - Import existing components
   - Layout with cards
   - Style with design system

3. **Test (5 min):**
   - View project
   - Verify all fields show
   - Check formatting

**Total: 40 minutes = Ready for demo!**

---

**Should I implement this now?** 🚀

It's a small enhancement with big visual impact for the demo!

